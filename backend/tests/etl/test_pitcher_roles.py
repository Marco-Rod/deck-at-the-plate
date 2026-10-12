from etl.services.pitcher_roles import classify_pitcher_role


def test_generic_pitcher_with_majority_starts_becomes_starter():
    assert classify_pitcher_role("P", games=10, starts=6) == "SP"


def test_generic_pitcher_without_majority_starts_becomes_reliever():
    assert classify_pitcher_role("P", games=18, starts=1) == "RP"


def test_pitcher_without_appearance_evidence_remains_generic():
    assert classify_pitcher_role("P", games=0, starts=0) == "P"


def test_existing_specific_role_is_preserved():
    assert classify_pitcher_role("CL", games=20, starts=0) == "CL"
