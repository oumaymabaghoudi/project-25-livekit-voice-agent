from contextlib import closing

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import os
from uuid import uuid4
from dotenv import load_dotenv
from livekit import api as livekit_api

from booking_store import (
    open_db,
    check_availability,
    create_reservation,
)
load_dotenv(".env.local")

app = FastAPI(title="Project 25 - Reservation API")


class ReservationRequest(BaseModel):
    name: str
    date: str
    time: str


@app.get("/")
def home():
    return {"message": "Project 25 API is running"}


@app.get("/availability")
def get_availability(date: str, time: str):
    result = check_availability(date, time)
    return {"result": result}


@app.get("/reservations")
def get_reservations():
    with closing(open_db()) as db:
        rows = db.execute(
            """
            SELECT id, customer_name, date, time
            FROM reservations
            ORDER BY date, time
            """
        ).fetchall()

    return [
        {
            "id": row[0],
            "name": row[1],
            "date": row[2],
            "time": row[3],
        }
        for row in rows
    ]


@app.post("/reservations")
def add_reservation(reservation: ReservationRequest):
    result = create_reservation(
        reservation.name,
        reservation.date,
        reservation.time,
    )

    if not result.startswith("Reservation confirmed"):
        raise HTTPException(status_code=400, detail=result)

    return {"message": result}
@app.post("/token", status_code=201)
def create_livekit_token():
    """Generate a token for a private voice-agent session."""

    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")
    server_url = os.getenv("LIVEKIT_URL")

    if not all([api_key, api_secret, server_url]):
        raise HTTPException(
            status_code=500,
            detail="LiveKit server configuration is missing."
        )

    # Each conversation gets its own private room.
    room_name = f"reservation-{uuid4().hex}"
    participant_id = f"user-{uuid4().hex}"

    token = (
        livekit_api.AccessToken(api_key, api_secret)
        .with_identity(participant_id)
        .with_name("Visitor")
        .with_grants(
            livekit_api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=True,
                can_subscribe=True,
            )
        )
        .with_room_config(
            livekit_api.RoomConfiguration(
                agents=[
                    livekit_api.RoomAgentDispatch(
                        agent_name="agent"
                    )
                ]
            )
        )
        .to_jwt()
    )

    return {
        "server_url": server_url,
        "participant_token": token,
    }