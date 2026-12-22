from pricing import total


def test_total():
    assert total([100.0, 50.0], 10) == 135.0
