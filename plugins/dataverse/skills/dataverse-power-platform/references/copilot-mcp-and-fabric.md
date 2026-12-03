# Managed Dataverse MCP (`/api/mcp`), Copilot Studio & Fabric Link Guide

## 1. Enabling Official Managed Dataverse MCP (`https://<org>.crm.dynamics.com/api/mcp`)

1. Open **Power Platform Admin Center** -> **Environments** -> `<Environment>` -> **Settings** -> **Product** -> **Features**.
2. Enable **Dataverse Model Context Protocol (MCP)** and allowlist non-Microsoft MCP client App IDs if connecting from Claude Desktop/Code or custom MCP hosts.
3. Remote managed `/api/mcp` automatically enforces the signed-in user's **Dataverse Security Roles**, **Business Unit**, and **Column-Level Security**.

---

## 2. Copilot Studio Agents Grounded on Dataverse

- **Dataverse Knowledge Sources**: Attach Dataverse tables (with synonyms and column descriptions!) as structured Knowledge so Copilot Studio translates natural language into governed queries honoring caller RLS.
- **Autonomous Event Triggers**: Trigger autonomous Copilot Studio agents from `When a row is added, modified or deleted` in Dataverse, passing explicit `Select columns` and `Filter rows` to bound agent invocations and Copilot credit usage.
- **AI Builder Prompt Columns**: Embed parameterized GPT prompts directly on Dataverse tables or inside Power Automate (`Predict` action) for classification, summarization, and entity extraction.

---

## 3. Microsoft Fabric Link for Dataverse (Zero-ETL Delta Lake)

For enterprise BI (>100K rows, historical joins across D365 Finance & Operations + Dataverse + external data):
1. Link your Dataverse environment to a **Microsoft Fabric Workspace** in the same Azure region (zero data movement shortcuts!).
2. Dataverse maintains live **OneLake Delta tables** automatically - Power BI **Direct Lake** queries OneLake directly with zero impact on Dataverse operational SQL or the 6,000-request Service Protection API quota!
