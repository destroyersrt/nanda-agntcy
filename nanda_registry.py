# nanda_index_server.py

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import uvicorn
import httpx
import json
from datetime import datetime

app = FastAPI(title="Nanda Index Server", version="1.0.0")

# Configuration
AGNTCY_ADAPTER_URL = "http://localhost:4501"

class AgentLookupRequest(BaseModel):
    agent_id: str

class AgentLookupResponse(BaseModel):
    agent_id: str
    registry_id: str
    agent_name: str
    version: str
    description: str
    capabilities: List[str]
    agent_url: str
    api_url: Optional[str] = ""
    last_updated: str
    schema_version: str
    source_schema: str

class NandaIndexServer:
    """
    Main Nanda Index Server
    - Handles all agent lookups
    - Routes to appropriate registry (main or private)
    - Returns unified Nanda AgentFacts format
    """
    
    def __init__(self):
        self.main_registry: Dict[str, Dict] = {}
        self.adapters = {
            "agntcy": AGNTCY_ADAPTER_URL
        }
        
        # Seed with demo data
        self._seed_main_registry()
    
    def _seed_main_registry(self):
        """Add demo agents to main Nanda registry"""
        demo_agents = [
            {
                "agent_id": "financial-analyzer",
                "registry_id": "nanda-main",
                "agent_name": "financial-analyzer",
                "version": "v1.0.0",
                "description": "Financial data analysis and reporting agent",
                "capabilities": ["analysis", "reporting", "forecasting"],
                "agent_url": "https://nanda.example.com/agents/financial",
                "api_url": "https://api.nanda.example.com/financial",
                "last_updated": datetime.now().isoformat(),
                "schema_version": "nanda-v1",
                "source_schema": "nanda"
            },
            {
                "agent_id": "customer-support",
                "registry_id": "nanda-main",
                "agent_name": "customer-support",
                "version": "v2.1.0",
                "description": "Customer support and ticket management agent",
                "capabilities": ["chat", "ticket_management", "email_support"],
                "agent_url": "https://nanda.example.com/agents/support",
                "api_url": "https://api.nanda.example.com/support",
                "last_updated": datetime.now().isoformat(),
                "schema_version": "nanda-v1",
                "source_schema": "nanda"
            }
        ]
        
        for agent in demo_agents:
            self.main_registry[agent["agent_id"]] = agent
            print(f"✅ Registered in main registry: {agent['agent_id']}")
    
    async def lookup(self, agent_identifier: str) -> Optional[Dict[str, Any]]:
        """
        Main lookup function - routes to appropriate registry
        
        Args:
            agent_identifier:
                - "@agntcy:AgentName" → routes to AGNTCY adapter
                - "AgentName" → looks up in main Nanda registry
        
        Returns:
            Nanda AgentFacts format (unified across all registries)
        """
        
        print(f"\n{'='*70}")
        print(f"🔍 NANDA INDEX: Received lookup request: {agent_identifier}")
        print(f"{'='*70}")
        
        # Parse the identifier
        if agent_identifier.startswith("@"):
            agent_identifier = agent_identifier[1:]  # Remove @
        
        # Check if it's a private registry lookup
        if ":" in agent_identifier:
            parts = agent_identifier.split(":", 1)
            if len(parts) == 2:
                registry_id, agent_name = parts
                print(f"📡 Routing to private registry: {registry_id}")
                print(f"   Agent name: {agent_name}")
                return await self._lookup_private_registry(registry_id, agent_name)
        
        # Otherwise, lookup in main Nanda registry
        print(f"📚 Looking up in main Nanda registry")
        result = self.main_registry.get(agent_identifier)
        
        if result:
            print(f"✅ Found in main registry: {agent_identifier}")
        else:
            print(f"❌ Not found in main registry: {agent_identifier}")
        
        return result
    
    async def _lookup_private_registry(
        self, 
        registry_id: str, 
        agent_name: str
    ) -> Optional[Dict[str, Any]]:
        """
        Route lookup to private registry adapter
        
        The adapter handles:
        1. Querying the actual registry
        2. Schema translation
        3. Returning Nanda format
        """
        
        if registry_id not in self.adapters:
            print(f"❌ Unknown registry: {registry_id}")
            return None
        
        adapter_url = self.adapters[registry_id]
        print(f"🌐 Calling adapter: {adapter_url}")
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                query_url = f"{adapter_url}/query/{agent_name}"
                print(f"📞 Requesting: {query_url}")
                
                response = await client.get(query_url)
                
                if response.status_code == 404:
                    print(f"❌ Agent not found: {agent_name}")
                    return None
                
                if response.status_code != 200:
                    print(f"❌ Adapter error: {response.status_code}")
                    print(f"   Response: {response.text}")
                    return None
                
                result = response.json()
                print(f"✅ Received Nanda-formatted response from adapter")
                print(f"📋 Final Nanda AgentFacts:")
                print(json.dumps(result, indent=2))
                
                return result
                
        except Exception as e:
            print(f"❌ Error calling adapter: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def list_registries(self) -> Dict[str, Any]:
        """List all available registries"""
        return {
            "main_registry": {
                "id": "nanda-main",
                "agent_count": len(self.main_registry),
                "agents": list(self.main_registry.keys())
            },
            "private_registries": [
                {
                    "id": reg_id,
                    "adapter_url": url,
                    "status": "active"
                }
                for reg_id, url in self.adapters.items()
            ]
        }


# Initialize server
nanda_server = NandaIndexServer()

# API Endpoints

@app.get("/")
async def root():
    return {
        "service": "Nanda Index Server",
        "version": "1.0.0",
        "description": "Federated agent registry index with multi-registry support"
    }

@app.get("/health")
async def health():
    return {"status": "healthy"}

@app.get("/registries")
async def list_registries():
    """List all available registries"""
    return nanda_server.list_registries()

@app.post("/lookup", response_model=AgentLookupResponse)
async def lookup_agent(request: AgentLookupRequest):
    """
    Main lookup endpoint - accepts any agent identifier
    
    Examples:
    - {"agent_id": "@agntcy:my-agent"} → routes to AGNTCY adapter
    - {"agent_id": "financial-analyzer"} → looks up in main registry
    """
    result = await nanda_server.lookup(request.agent_id)
    
    if not result:
        raise HTTPException(
            status_code=404, 
            detail=f"Agent not found: {request.agent_id}"
        )
    
    return result


if __name__ == "__main__":
    print("="*70)
    print("🚀 Starting Nanda Index Server on port 4400")
    print("="*70)
    print(f"📡 AGNTCY Adapter: {AGNTCY_ADAPTER_URL}")
    print("="*70)
    
    uvicorn.run(app, host="0.0.0.0", port=4401, log_level="info")