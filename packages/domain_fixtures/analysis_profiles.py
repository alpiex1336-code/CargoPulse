"""Versioned illustrative Recover networks; the legacy generator is unchanged.

These deliberately constructed profiles are engineering examples, not calibrated
airline traffic. BALANCED_FEASIBLE has three departures at +2/+4/+6 hours and
arrivals at +4/+6/+8 hours, each with ceil(count/3) slots. All other profiles
modify explicitly declared physical resources or evidence, never solver outputs.
"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone

from cargopulse_contracts import ScenarioSnapshot
from cargopulse_contracts.analysis import Profile

from .generator import make_snapshot

GENERATOR_VERSION = "recover-analysis-profiles-v2"
PROFILES = {
    "BALANCED_FEASIBLE", "CAPACITY_PRESSURE", "CONNECTION_SHOCK",
    "DG_COLD_CHAIN_RESTRICTED", "MISSING_EVIDENCE", "ADVERSARIAL_EDGE_CASES",
}


def make_recover_profile(
    profile: Profile, seed: int = 109, count: int = 50, as_of: datetime | None = None
) -> ScenarioSnapshot:
    """Return a schema-valid immutable synthetic source, including negative cases.

    Duplicate identifiers are intentionally excluded: those are input-validation
    tests, not persistable ScenarioSnapshots. Adversarial odd seeds have an
    oversized unit and impossible hard commitment; even seeds have zero routes.
    """
    if profile not in PROFILES:
        raise ValueError("Unknown Recover analysis profile")
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 1200:
        raise ValueError("count must be an integer from 1 to 1200")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 1_000_000:
        raise ValueError("seed must be an integer from 0 to 1000000")
    at = (as_of or datetime.now(timezone.utc)).replace(microsecond=0)
    if at.tzinfo is None or at.utcoffset() != timedelta(0):
        raise ValueError("as_of must be timezone-aware UTC")
    data = make_snapshot(count, seed, at).model_dump(mode="json")

    def iso(hours):
        return (at + timedelta(hours=hours)).isoformat()

    template_flight = data["flights"][0]
    template_window = data["handling_windows"][0]
    template_permission = data["route_permissions"][0]
    flights, windows, permissions = [], [], []
    for index in range(3):
        departure = 2 + 2 * index
        slots = (count + 2) // 3
        if profile == "CAPACITY_PRESSURE":
            slots = (count - 1) // 3 + (index < (count - 1) % 3)
        flight = deepcopy(template_flight)
        flight.update(
            id=f"V2-F-{index + 1}", flight_number=f"SYNV2{index + 1}",
            destination="FRA", departure_at=iso(departure),
            arrival_at=iso(departure + 2), cutoff_at=iso(departure - 0.5),
            is_freighter=True, free_mass_kg=str(slots * 1500),
            free_volume_m3=str(slots * 8),
        )
        flight["positions"][0].update(
            slot_count=slots, free_mass_kg=str(slots * 1500), free_volume_m3=str(slots * 8)
        )
        flights.append(flight)
        window = deepcopy(template_window)
        window.update(id=f"V2-H-{index + 1}", start_at=iso(departure - 1),
                      end_at=iso(departure - 0.5), capacity_units=slots)
        windows.append(window)
    for index, unit in enumerate(data["cargo_units"]):
        # The legacy seeded class mix remains illustrative, but all units fit a
        # declared 1,500 kg / 8 m3 conservative slot in the balanced profile.
        mass = 700 + (seed * 17 + index * 41) % 500
        unit.update(destination="FRA", actual_mass_kg=str(mass), actual_volume_m3="4",
                    ready_at=iso(0), commitment_at=iso(4))
        unit["pieces"][0].update(mass_kg=str(mass - 50), volume_m3="4")
        for flight in flights:
            permission = deepcopy(template_permission)
            permission.update(cargo_unit_id=unit["id"], flight_id=flight["id"])
            permissions.append(permission)

    connections = []
    if profile == "CONNECTION_SHOCK":
        # A valid HKG->SIN->FRA pair, plus a direct late alternative. The
        # outbound transfer misses minimum transfer + handling, so it is blocked.
        flights[0].update(destination="SIN", destination_timezone="Asia/Singapore",
                          arrival_at=iso(3))
        flights[1].update(origin="SIN", origin_timezone="Asia/Singapore",
                          departure_at=iso(3.75), cutoff_at=iso(3.25), arrival_at=iso(6))
        windows[1].update(airport="SIN", start_at=iso(3), end_at=iso(3.25))
        connections = [dict(inbound_flight_id=flights[0]["id"],
                            outbound_flight_id=flights[1]["id"], min_transfer_seconds=1800,
                            verification=deepcopy(template_flight["capacity_verification"]))]
    elif profile == "DG_COLD_CHAIN_RESTRICTED":
        restricted = data["cargo_units"][-1]
        restricted.update(service_class="PHARMA", requires_cold_chain=True, uld_type="RKN")
        flights[1]["is_freighter"] = False
        data["cargo_units"][0]["dg_class"] = "FREIGHTER_ONLY"
        for permission in permissions:
            if permission["cargo_unit_id"] == restricted["id"]:
                permission["cold_chain"]["state"] = "UNKNOWN"
    elif profile == "MISSING_EVIDENCE":
        flights[-1]["free_mass_kg"] = None
        for permission in permissions:
            if int(permission["cargo_unit_id"].split("-")[-1]) % 3 == 1:
                permission["customs"]["state"] = "UNKNOWN"
    elif profile == "ADVERSARIAL_EDGE_CASES":
        if seed % 2 == 0:
            flights, windows, permissions = [], [], []
        else:
            unit = data["cargo_units"][0]
            unit.update(actual_mass_kg="1000000", contractual_latest_arrival=iso(1))
            unit["pieces"][0]["mass_kg"] = "999950"
            windows[0]["capacity_units"] = 0

    data.update(
        event_id=f"recover-v2-{profile}-{seed}-{count}-{at.strftime('%Y%m%dT%H%M%S')}",
        title=f"Synthetic {profile} / {count} ULDs / seed {seed}",
        valid_until=iso(1), flights=flights, handling_windows=windows,
        route_permissions=permissions, connections=connections,
    )
    data["provenance"].update(source_id=GENERATOR_VERSION,
        source_record_ids=[f"profile-{profile}", f"seed-{seed}", f"count-{count}",
                           "illustrative-envelope-not-airline-calibrated"])
    data["policy"].update(id="synthetic-recover-analysis-v2", version="2.0.0",
                         max_paths_per_unit=100)
    return ScenarioSnapshot.model_validate(data)
