def test_matcher_meets_documented_evaluation_baseline(capabilities, all_initiatives):
    from roadmap.evaluate import evaluate_fixture

    result = evaluate_fixture(capabilities, all_initiatives)

    assert result["precision"] >= 1.0
    assert result["recall"] >= 1.0
    assert result["correctly_unsuggested"] >= 2
