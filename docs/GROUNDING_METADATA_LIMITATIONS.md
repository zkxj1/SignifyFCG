# Grounding Metadata Limitations and Future Enhancements

## Current Status (October 2025)

The Signify FCG system uses Google Gemini's `google_search` tool for web search grounding during fact-checking. However, there's a critical limitation affecting the quality of our fact-checks.

### The Issue

**Gemini is not performing actual Google searches** despite:
- The `google_search` tool being properly configured and passed to the API
- Explicit prompt instructions to search for information about claims
- AFC (Automatic Function Calling) being enabled with `max_remote_calls: 10`

### Symptoms

1. All sessions show: `✅ Web search grounding ACTIVE - 0 queries, 0 results`
2. The `assessment.grounding_metadata` field contains empty arrays:
```json
{
  "search_queries": [],
  "web_results": [],
  "citations": [],
  "retrieval_queries": []
}
```
3. Fact-checking relies solely on Gemini's training data, not current information

### Root Cause

This is a known limitation with the basic `google_search` tool in the Gemini API. The model receives the tool configuration but chooses to return JSON responses directly without making tool calls for searches.

## Impact

- **No real-time information**: Cannot verify recent events or current statistics
- **Limited source citations**: Cannot provide authoritative sources for claims
- **Reduced credibility**: Fact-checks lack external validation
- **Potential inaccuracies**: Relying on potentially outdated training data

## Recommended Solutions

### 1. Upgrade to Vertex AI (Recommended)
- Use `google_search_retrieval` instead of basic `google_search`
- Supports dynamic threshold control (0.0 to 1.0)
- Better integration with grounding
- Requires Google Cloud project setup

### 2. Implement Two-Step Process
```python
# Step 1: Ask Gemini what to search
search_queries = await get_search_queries_from_gemini(claims)

# Step 2: Perform searches manually
search_results = await perform_web_searches(search_queries)

# Step 3: Pass results back to Gemini for analysis
verification = await verify_with_search_results(claims, search_results)
```

### 3. Use Function Calling Mode
Configure Gemini to explicitly call search functions:
```python
tools = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="search_web",
                description="Search the web for information",
                parameters={...}
            )
        ]
    )
]
```

### 4. Alternative APIs
Consider APIs with built-in web search:
- **Perplexity AI**: Built-in web search with citations
- **Claude with MCP**: Can use web search tools
- **Custom RAG**: Build retrieval-augmented generation system

## Implementation Status

### Completed Fixes (October 2025)
- ✅ Enhanced prompts with explicit search instructions
- ✅ Fixed grounding metadata extraction and storage
- ✅ Improved JSON parsing for malformed responses
- ✅ Fixed error handling to properly mark failures
- ✅ Added red flags aggregation from claims to assessment

### Infrastructure Ready
The system is fully prepared to capture and store grounding metadata:
- MongoDB schema supports grounding_metadata field
- Extraction logic handles all metadata fields
- UI can display search queries and citations when available

## Future Development Priority

**HIGH PRIORITY**: Implement proper web search grounding using one of the recommended solutions above. This is critical for:
- Verifying current events and breaking news
- Fact-checking statistical claims with latest data
- Providing authoritative source citations
- Building user trust through transparency

## Testing Recommendations

When implementing a solution:
1. Test with claims about recent events (within last week)
2. Verify search queries are being generated
3. Ensure web results are properly extracted
4. Confirm citations appear in final assessment
5. Validate that grounding_metadata contains actual data

## Related Files
- `/services/gemini_prompt_engine.py`: Main grounding implementation
- `/services/fcg_gemini_service.py`: Service that processes documents
- `/models/fcg_schemas.py`: Database schema with grounding_metadata field

---
*Last Updated: October 9, 2025*
*Issue Identified During: Session processing for 1976003299280290272_20251009_051733*