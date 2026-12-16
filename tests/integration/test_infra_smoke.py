"""
Smoke tests proving the integration test infrastructure itself works:
real Mongo (replica set), Postgres, and Redis are reachable through the
real DI container, and the full FastAPI app boots its real lifespan
(DB resource init + background scheduler tasks) against them.
"""
import pytest


class LiveInfraSmokeTests:
    async def test_mongo_replica_set_is_reachable_and_healthy(self, mongo_client):
        hello = await mongo_client.admin.command("hello")

        assert hello["setName"] == "rs0"
        assert hello["isWritablePrimary"] is True

    async def test_postgres_is_reachable(self, sqlalchemy_engine):
        from sqlalchemy import text

        async with sqlalchemy_engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            assert result.scalar() == 1

    async def test_redis_is_reachable(self, redis_client):
        assert await redis_client.ping() is True

    async def test_mongo_transaction_commits_across_collections(self, mongo_client):
        # Proves the earlier --replSet fix actually enables real
        # multi-document transactions, not just a reachable server.
        db = mongo_client["intilaq_integration_smoke_db"]
        async with await mongo_client.start_session() as session:
            async with session.start_transaction():
                await db.collection_a.insert_one(
                    {"_id": "smoke-a"}, session=session
                )
                await db.collection_b.insert_one(
                    {"_id": "smoke-b"}, session=session
                )

        assert await db.collection_a.find_one({"_id": "smoke-a"}) is not None
        assert await db.collection_b.find_one({"_id": "smoke-b"}) is not None

        await db.collection_a.delete_many({})
        await db.collection_b.delete_many({})


class AppLifespanSmokeTests:
    async def test_app_boots_and_responds_through_the_asgi_transport(self, client):
        response = await client.get("/docs")

        assert response.status_code == 200
