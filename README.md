# NANDA-AGNTCY Bridge

A proof-of-concept integration that enables NANDA's federated registry system to discover and query agents from Agntcy's Agent Directory Service (ADS).

## Overview

This system demonstrates that NANDA can find agents listed on Agntcy's Agent Directory Service and translate them into NANDA's AgentFacts format. This creates a bridge between two different agent registry systems, enabling cross-registry agent discovery.

**⚠️ Important Note:** This implementation does **NOT** map the skill taxonomy as of now. It extracts skill names from OASF (Open Agent Schema Format) records but does not perform any taxonomy mapping or skill standardization. This is purely a showcase of cross-registry agent discovery.

## Architecture

The system follows a three-tier architecture:

```
┌─────────────────────────────────────────────────────────────┐
│                    NANDA Index Server                        │
│                     (Port 4401)                              │
│  • Main entry point for all agent lookups                   │
│  • Routes queries to appropriate registries/adapters        │
│  • Returns unified NANDA AgentFacts format                  │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ├─ Main Registry (In-memory)
                       │  └─ Demo agents: financial-analyzer,
                       │                  customer-support
                       │
                       └─ Private Registry Adapters
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                   AGNTCY Adapter                             │
│                    (Port 4501)                               │
│  • Queries AGNTCY ADS via gRPC SDK                          │
│  • Translates OASF → NANDA AgentFacts                       │
│  • Extracts skills (NO taxonomy mapping)                    │
└──────────────────────┬──────────────────────────────────────┘
                       │ gRPC SDK
                       ▼
┌─────────────────────────────────────────────────────────────┐
│              AGNTCY Agent Directory Service                  │
│                   (dirctl - Port 8888)                       │
│  • Stores agent records in OASF format                      │
│  • Provides search and pull operations                      │
│  • Source of truth for Agntcy agents                        │
└─────────────────────────────────────────────────────────────┘
```

### Data Flow

1. **Query**: Client sends lookup request to NANDA Index Server
   - Format: `@agntcy:agent-name` or `@agent-name`

2. **Routing**: NANDA Index Server routes based on identifier
   - `@agntcy:*` → Routes to AGNTCY Adapter
   - Plain names → Looks up in main NANDA registry

3. **Translation**: AGNTCY Adapter queries ADS and translates
   - Queries ADS using agent name
   - Retrieves OASF record
   - Translates to NANDA AgentFacts format
   - Extracts skills without taxonomy mapping

4. **Response**: Unified NANDA AgentFacts returned to client

## Prerequisites

1. **AGNTCY ADS Server**: Must be running via `dirctl` on port **8888**
   ```bash
   # Start the ADS server (dirctl should be in your PATH or at /opt/homebrew/bin/dirctl)
   dirctl start
   # This will start the ADS server on localhost:8888
   ```

2. **Python Dependencies**: Install required packages
   ```bash
   # Using uv (recommended)
   uv sync
   ```

3. **Agent Registration**: You **must first upload an agent to ADS** before it can be discovered
   - Use the provided `helper-agent.json` as an example
   - Upload it to ADS using dirctl or the SDK
   ```bash
   # Example: Push the helper-agent to ADS
   dirctl push helper-agent.json
   ```

## Running the System

### Step 1: Start AGNTCY ADS (dirctl)

Ensure the AGNTCY Agent Directory Service is running on port 8888:

```bash
dirctl start
# Verify it's running on localhost:8888
```

### Step 2: Start the AGNTCY Adapter

The adapter connects to ADS and translates OASF to NANDA format:

```bash
python agntcy_registry.py
# Runs on http://localhost:4501
```

You should see:
```
✅ AGNTCY SDK Client initialized at localhost:8888
INFO:     Started server process
INFO:     Uvicorn running on http://0.0.0.0:4501
```

### Step 3: Start the NANDA Index Server

The main server that handles all lookups:

```bash
python nanda_registry.py
# Runs on http://localhost:4401
```

You should see:
```
✅ Registered in main registry: financial-analyzer
✅ Registered in main registry: customer-support
======================================================================
🚀 Starting Nanda Index Server on port 4401
======================================================================
📡 AGNTCY Adapter: http://localhost:4501
======================================================================
```

## Testing the System

### Test 1: Query Main NANDA Registry

```bash
curl -X POST http://localhost:4401/lookup \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "financial-analyzer"}' | jq
```

Expected response:
```json
{
  "agent_id": "financial-analyzer",
  "registry_id": "nanda-main",
  "agent_name": "financial-analyzer",
  "version": "v1.0.0",
  "description": "Financial data analysis and reporting agent",
  "capabilities": ["analysis", "reporting", "forecasting"],
  "agent_url": "https://nanda.example.com/agents/financial",
  "api_url": "https://api.nanda.example.com/financial",
  "last_updated": "2025-11-03T...",
  "schema_version": "nanda-v1",
  "source_schema": "nanda"
}
```

### Test 2: Query AGNTCY Agent (via Adapter)

First, ensure you've uploaded the helper-agent to ADS:

```bash
# Upload the agent to ADS
dirctl push helper-agent.json
```

Then query it through NANDA:

```bash
curl -X POST http://localhost:4401/lookup \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "@agntcy:helper-agent"}' | jq
```

Expected response (NANDA AgentFacts format):
```json
{
  "agent_id": "@agntcy:helper-agent",
  "registry_id": "agntcy",
  "agent_name": "helper-agent",
  "version": "v1.0.0",
  "description": "insert description here",
  "capabilities": ["image_segmentation"],
  "agent_url": "https://github.com/agntcy/oasf/blob/main/record",
  "api_url": "",
  "last_updated": "2025-08-11T16:20:37.159072Z",
  "schema_version": "nanda-v1",
  "source_schema": "oasf",
  "oasf_schema_version": "0.7.0"
}
```

### Test 3: List Available Registries

```bash
curl http://localhost:4401/registries
```

Expected response:
```json
{
  "main_registry": {
    "id": "nanda-main",
    "agent_count": 2,
    "agents": ["financial-analyzer", "customer-support"]
  },
  "private_registries": [
    {
      "id": "agntcy",
      "adapter_url": "http://localhost:4501",
      "status": "active"
    }
  ]
}
```

## Example Agent: helper-agent.json

The `helper-agent.json` file demonstrates the OASF format used by AGNTCY:

```json
{
    "name": "helper-agent",
    "version": "v1.0.0",
    "description": "insert description here",
    "schema_version": "0.7.0",
    "skills": [
        {
            "id": 201,
            "name": "images_computer_vision/image_segmentation"
        }
    ],
    "authors": ["Jane Doe"],
    "created_at": "2025-08-11T16:20:37.159072Z",
    "locators": [
        {
            "type": "source_code",
            "url": "https://github.com/agntcy/oasf/blob/main/record"
        }
    ]
}
```

**Note**: You must push this agent to ADS before it can be discovered:
```bash
dirctl push helper-agent.json
```

## Configuration

### AGNTCY Adapter Configuration

Edit `agntcy_registry.py` to configure:

- `AGNTCY_SERVER`: Address of ADS server (default: `localhost:8888`)
- `DIRCTL_PATH`: Path to dirctl binary (default: `/opt/homebrew/bin/dirctl`)

```python
# Configuration
AGNTCY_SERVER = "localhost:8888"
DIRCTL_PATH = "/opt/homebrew/bin/dirctl"
```

### NANDA Index Server Configuration

Edit `nanda_registry.py` to configure:

- `AGNTCY_ADAPTER_URL`: URL of AGNTCY adapter (default: `http://localhost:4501`)
- Port: Server port (default: `4401`)

```python
# Configuration
AGNTCY_ADAPTER_URL = "http://localhost:4501"
```

## Limitations

1. **No Skill Taxonomy Mapping**: The system extracts skill names from OASF records but does not perform any taxonomy mapping. Skills are taken as-is from the source.

2. **No Semantic Search**: Agent discovery is name-based only. No semantic or capability-based search is implemented.

3. **Basic Translation**: The OASF → NANDA translation is minimal. Complex OASF fields may not be fully represented in NANDA format.

4. **Synchronous Queries**: Each lookup requires real-time calls to ADS. No caching is implemented.

5. **Single Adapter**: Currently only supports AGNTCY ADS. Additional adapters would need to be implemented for other registries.

## Architecture Notes

This bridge demonstrates the concept of **federated agent registries** where:

- Each registry maintains its own schema and storage
- Adapters handle schema translation
- A central index provides unified discovery
- Agents remain in their native registries

This approach allows different agent ecosystems to maintain their independence while enabling cross-ecosystem discovery and interoperability.
