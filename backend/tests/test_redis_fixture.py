async def test_redis_fixture_uses_test_db_and_is_empty(redis_client):
    assert redis_client.connection_pool.connection_kwargs["db"] == 15
    assert await redis_client.dbsize() == 0
    await redis_client.set("k", "v")
    assert await redis_client.get("k") == b"v"


async def test_redis_is_empty_again_for_next_test(redis_client):
    assert await redis_client.dbsize() == 0
