import asyncio
def pytest_collection_modifyitems(session, config, items):
    from app import v29
    async def idle(): await asyncio.sleep(3600)
    v29._scheduler=idle
