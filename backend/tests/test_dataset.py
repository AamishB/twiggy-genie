from app.db.seed import DEFAULT_DATA_DIR, load


def test_dataset_is_valid_and_complete():
    restaurants, dishes = load(DEFAULT_DATA_DIR)

    assert len(restaurants) == 120
    assert len(dishes) == 3000