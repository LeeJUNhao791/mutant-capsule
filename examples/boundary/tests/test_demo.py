from demo import eligible


def test_return_type():
    assert isinstance(eligible(18), bool)
