"""Integration with the real official MCP client over stdio."""

import asyncio
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from education_harness.db import HarnessDB
from education_harness.engine import EducationHarnessEngine
from education_harness.ingest import ingest_json_curriculum

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP SDK extra is not installed")
class MCPTransportTest(unittest.TestCase):
    def test_stdio_and_actor_bound_exam(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with TemporaryDirectory() as directory:
            db = HarnessDB(Path(directory) / "test.sqlite")
            ingest_json_curriculum(db, ROOT / "examples/sanitized_sample_curriculum.json")
            EducationHarnessEngine(db).upsert_teacher("demo", "Demo", "G1", "L01")

            async def run():
                server = StdioServerParameters(
                    command=sys.executable,
                    args=["-m", "education_harness", "--db", str(db.db_path), "mcp", "demo"],
                    env={"PYTHONPATH": ":".join(sys.path), "PYTHONDONTWRITEBYTECODE": "1"},
                )
                async with stdio_client(server) as (read, write):
                    async with ClientSession(read, write) as client:
                        await client.initialize()
                        registered = await client.list_tools()
                        self.assertEqual(len(registered.tools), 14)

                        async def call(tool, **arguments):
                            return await client.call_tool(tool, {"request_id": tool, "arguments": arguments})

                        first = await call("get_curriculum")
                        self.assertFalse(first.isError)
                        self.assertTrue(first.structuredContent["found"])
                        self.assertTrue((await call("get_teacher_profile", teacher_id="other")).isError)
                        started = await call("start_assessment")
                        self.assertTrue(started.structuredContent["started"])
                        self.assertTrue((await call("get_demo")).isError)
                        self.assertTrue((await call("search_knowledge", query="电风扇")).isError)

            asyncio.run(asyncio.wait_for(run(), 15))
