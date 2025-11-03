# agntcy_adapter.py

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import uvicorn
import json
from datetime import datetime
import asyncio
import os

# AGNTCY SDK
from agntcy.dir_sdk.client import Config, Client
from agntcy.dir_sdk.models import *
from google.protobuf.json_format import MessageToJson, MessageToDict


app = FastAPI(title="AGNTCY Registry Adapter", version="1.0.0")

# Configuration
AGNTCY_SERVER = "localhost:8888"
DIRCTL_PATH = "/opt/homebrew/bin/dirctl"  # optional, only if dirctl is used


# Request / Response Models
class AgentQueryRequest(BaseModel):
    agent_name: str

class NandaAgentFacts(BaseModel):
    agent_id: str
    registry_id: str
    agent_name: str
    version: str
    description: str
    capabilities: List[str]
    agent_url: str
    api_url: str
    last_updated: str
    schema_version: str
    source_schema: str
    oasf_schema_version: str

# Adapter
class AGNTCYAdapter:
    def __init__(self):
        self.registry_id = "agntcy"

        # Initialize client (using Config)
        config = Config(
            server_address=AGNTCY_SERVER,
            dirctl_path=DIRCTL_PATH
            # spiffe_socket_path="/tmp/agent.sock"  # uncomment if using SPIRE mTLS
        )
        self.client = Client(config)
        print(f"✅ AGNTCY SDK Client initialized at {AGNTCY_SERVER}")

    async def query_agent(self, agent_name: str) -> Optional[Dict[str, Any]]:
        """
        Query AGNTCY Directory for an agent by its name and return the record data.
        """

        try:
            # Build the query
            search_query = search_v1.RecordQuery(
                type=search_v1.RecordQueryType.RECORD_QUERY_TYPE_NAME,
                value=agent_name
            )

            search_request = search_v1.SearchRequest(
                queries=[search_query],
                limit=1
            )

            # Perform search (blocking SDK call wrapped in asyncio)
            search_result_list = await asyncio.to_thread(self.client.search, search_request)

            # Convert generator/iterator to list
            search_results = list(search_result_list)

            print(f"search results : {search_results}")
            if not search_results:
                print(f"❌ Agent '{agent_name}' not found")
                return None

            # Pull first result's CID
            fetched_cid = search_results[0].record_cid
            print(f"cid : {fetched_cid} ")
            refs = [core_v1.RecordRef(cid=fetched_cid)]
            pulled_records = self.client.pull(refs)
            print(f"pulled records: {pulled_records[0]}")

            # Convert record to dict
            pulled_record = pulled_records[0]  # first record
            record_dict = MessageToDict(pulled_record, preserving_proto_field_name=True)

            # unwrap 'data' if it exists
            oasf_data = record_dict.get("data", record_dict)

            print("Pulled object data:", json.dumps(oasf_data, indent=2))
            return oasf_data

        except Exception as e:
            print(f"❌ Error querying AGNTCY: {e}")
            import traceback
            traceback.print_exc()
            return None



    def translate_to_nanda(self, oasf_data: Dict[str, Any]) -> NandaAgentFacts:
        """Translate OASF → Nanda AgentFacts"""
        name = oasf_data.get("name", "unknown")
        version = oasf_data.get("version", "v0")
        agent_id = f"@{self.registry_id}:{name}"

        # Locators
        locators = oasf_data.get("locators", [])
        agent_url = ""
        api_url = ""
        for locator in locators:
            loc_type = locator.get("type", "").lower() if isinstance(locator, dict) else getattr(locator, "type", "").lower()
            url = locator.get("url", "") if isinstance(locator, dict) else getattr(locator, "url", "")
            if "source" in loc_type or "github" in loc_type:
                agent_url = url
            elif "api" in loc_type or "service" in loc_type:
                api_url = url
        if not agent_url and locators:
            first = locators[0]
            agent_url = first.get("url", "") if isinstance(first, dict) else getattr(first, "url", "")

        # Skills → capabilities
        skills = oasf_data.get("skills", [])
        capabilities = []
        for skill in skills:
            skill_name = skill.get("name", "") if isinstance(skill, dict) else getattr(skill, "name", "")
            if "/" in skill_name:
                skill_name = skill_name.split("/")[-1]
            capabilities.append(skill_name)

        return NandaAgentFacts(
            agent_id=agent_id,
            registry_id=self.registry_id,
            agent_name=name,
            version=version,
            description=oasf_data.get("description", ""),
            capabilities=capabilities,
            agent_url=agent_url,
            api_url=api_url,
            last_updated=oasf_data.get("created_at", datetime.now().isoformat()),
            schema_version="nanda-v1",
            source_schema="oasf",
            oasf_schema_version=oasf_data.get("schema_version", "unknown")
        )

# Initialize adapter
adapter = AGNTCYAdapter()

# FastAPI Endpoints
@app.get("/")
async def root():
    return {
        "service": "AGNTCY Registry Adapter",
        "version": "1.0.0",
        "agntcy_server": AGNTCY_SERVER,
        "uses_sdk": True
    }

@app.get("/health")
async def health():
    return {"status": "healthy", "agntcy_server": AGNTCY_SERVER, "sdk_client": "initialized"}

@app.post("/query", response_model=NandaAgentFacts)
async def query_agent(request: AgentQueryRequest):
    oasf_data = await adapter.query_agent(request.agent_name)
    if not oasf_data:
        raise HTTPException(status_code=404, detail=f"Agent '{request.agent_name}' not found")
    return adapter.translate_to_nanda(oasf_data)

@app.get("/query/{agent_name}", response_model=NandaAgentFacts)
async def query_agent_get(agent_name: str):
    return await query_agent(AgentQueryRequest(agent_name=agent_name))

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=4501, log_level="info")
