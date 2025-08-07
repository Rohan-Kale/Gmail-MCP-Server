import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from fastmcp import Client

client = Client("server.py")

async def main():
    async with client:
        await asyncio.sleep(1)
        await client.ping()

        tools = await client.list_tools()
        print(tools)

if __name__ == "__main__":
    asyncio.run(main())