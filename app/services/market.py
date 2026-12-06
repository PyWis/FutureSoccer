"""Aste degli agenti liberi."""
from sqlalchemy import or_, and_
from app import db
from app.models.team import Team, Player
from app.models.game import (FreeAgentListing, FreeAgentBid)
from app.utils.gameclock import (
    get_game_day_number,
)
from app.utils import ledger


def _listing_current_price(listing, current_day):
    days = max(0, current_day - listing.list_game_day)
    periods = days // 7
    price = listing.base_price * (0.7 ** periods)
    return max(200_000, round(price, -3))


def _process_free_agent_auctions():
    """Resolve closed auction windows and listings that reached the 90-day expiry."""
    current_day = get_game_day_number()
    changed = False

    # 1. Resolve listings whose auction window closed (7 days after the first
    #    bid) OR that reached the 90-day expiry. At expiry the player always
    #    leaves the market: if there are valid bids the highest one wins,
    #    otherwise the listing simply expires (handled in the no-winner branch).
    closed_listings = FreeAgentListing.query.filter(
        FreeAgentListing.status == 'active',
        or_(
            and_(FreeAgentListing.bid_window_end != None,
                 FreeAgentListing.bid_window_end < current_day),
            FreeAgentListing.expires_game_day <= current_day,
        ),
    ).all()

    for listing in closed_listings:
        bids = FreeAgentBid.query.filter_by(listing_id=listing.id).order_by(
            FreeAgentBid.amount.desc(), FreeAgentBid.bid_timestamp.asc()
        ).all()

        winner_bid = None
        for bid in bids:
            bidding_team = Team.query.get(bid.team_id)
            if bidding_team and bidding_team.budget >= bid.amount:
                winner_bid = bid
                break

        if winner_bid:
            winner_team = Team.query.get(winner_bid.team_id)
            ledger.record(winner_team, -winner_bid.amount, ledger.CAT_TRANSFER,
                          f'Acquisto {listing.player_name}')
            # Credit seller
            days_listed = current_day - listing.list_game_day
            seller_pct = 0.75 if days_listed <= 60 else 0.50
            if listing.seller_team_id:
                seller_team = Team.query.get(listing.seller_team_id)
                if seller_team:
                    ledger.record(seller_team, round(winner_bid.amount * seller_pct, -3),
                                  ledger.CAT_TRANSFER, f'Vendita {listing.player_name}')
            # Transfer player
            if listing.player_id:
                player = Player.query.get(listing.player_id)
                if player:
                    player.team_id = winner_team.id
                    player.is_free_agent = False
            listing.status = 'sold'
            for bid in bids:
                bid.status = 'won' if bid.id == winner_bid.id else 'lost'
        else:
            # No valid winner — expire and delete player
            if listing.player_id:
                player = Player.query.get(listing.player_id)
                if player:
                    db.session.delete(player)
            listing.player_id = None
            listing.status = 'expired'
            for bid in bids:
                bid.status = 'lost'
        changed = True

    if changed:
        db.session.commit()
