# Claude Code Instructions - Signify FCG

## MCP Configuration

ALWAYS connect to the following MCP servers when starting Claude Code sessions:

### 1. Context7 MCP Server
- **Purpose**: API documentation and library research
- **Status**: Auto-configured
- **Usage**: Always use Context7 when researching APIs
- **Configuration Command**:
  ```bash
  claude mcp add context7 -- npx -y @upstash/context7-mcp --api-key ctx7sk-e3164198-6168-458e-a555-eb263fa8cb68
  ```

### 2. MongoDB MCP Server
- **Purpose**: Direct MongoDB database access for Signify FCG
- **Status**: Configured and connected
- **Connection**: MongoDB Atlas cluster (signify_fcg database)
- **Configuration Command**:
  ```bash
  claude mcp add-json mongodb '{"command":"npx","args":["mongo-mcp","mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg?retryWrites=true&w=majority"]}'
  ```

### Verification
To verify all MCP connections are active, run:
```bash
claude mcp list
```

Expected output should show both servers connected:
- context7: ✓ Connected
- mongodb: ✓ Connected

This ensures consistent access to both Context7 and MongoDB MCP functionality for all Claude Code operations.

## Project-Specific Guidelines

- Use MongoDB MCP to update values in the database
- Use Context7 for researching social media platform APIs (Twitter, Facebook, Instagram, etc.)
- This project contains FCG (Fact-Checking Gateway) services for Gemini and XBot integration
