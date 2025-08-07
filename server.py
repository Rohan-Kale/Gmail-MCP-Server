import os
import asyncio
import nest_asyncio
from mcp.server.fastmcp import FastMCP
from tools.google import gmail_tools, GmailTool
from fastmcp.tools import Tool

nest_asyncio.apply()

work_dir = os.path.dirname(__file__)
gmail_tool = GmailTool(os.path.join(work_dir, 'client_secret.json'))

mcp = FastMCP("UnifiedServer", stateless_http=True)
mcp.add_tool(gmail_tool.send_email, name="Send_Email", description="Send an email.")
mcp.add_tool(gmail_tool.search_emails, name="Search_Emails", description="Search for emails.")
if __name__ == "__main__":
    mcp.run()