"""Import the active profile's explicitly reviewed historical study references."""
import json
from datetime import datetime, timezone
from urllib.request import urlopen

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.clinicaltrials import API, persist
from app.main import engine
from app.profiles import ACTIVE_PROFILE


def refresh():
    protocols = []
    for program in ACTIVE_PROFILE.reviewed_programs.values():
        for identifier in program.registry_ids:
            with urlopen(f"{API}/{identifier}", timeout=15) as response:
                protocol = json.load(response)["protocolSection"]
            actual = protocol["identificationModule"]["nctId"]
            sponsor = protocol["sponsorCollaboratorsModule"]["leadSponsor"]["name"]
            if actual != identifier or sponsor.casefold() != program.sponsor.casefold():
                raise ValueError(f"Unverified identity for reviewed study {identifier}")
            protocols.append(protocol)
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(18472201)"))
        for protocol in protocols:
            persist(session, ACTIVE_PROFILE, protocol, datetime.now(timezone.utc))
    return len(protocols)


if __name__ == "__main__":
    print(f"Imported {refresh()} verified program references.")
