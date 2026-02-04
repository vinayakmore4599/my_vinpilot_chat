# MCP Code Completion Server

An intelligent code completion, debugging, and suggestion system powered by Claude Sonnet 4.5 via Model Context Protocol (MCP).

## Features

- **🔍 Code Completion**: Context-aware code suggestions based on current file and imports
- **🐛 Debug Analysis**: Intelligent error analysis and fix suggestions
- **✨ Code Improvements**: Refactoring suggestions focusing on quality, performance, and readability
- **⚡ Smart Context**: AST-based snippet extraction with relevance ranking
- **💾 Caching**: Lazy validation cache for fast repeated requests
- **🔌 Dual Transport**: stdio (Claude Desktop) + HTTP/WebSocket (React UI)

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│ Claude Desktop  │────▶│  MCP Server      │────▶│ Claude Sonnet   │
│   (stdio)       │     │  (src/server.py) │     │     4.5 API     │
└─────────────────┘     └──────────────────┘     └─────────────────┘
                               ▲
                               │
┌─────────────────┐     ┌──────┴───────────┐
│   React UI      │────▶│  HTTP Bridge     │
│  (port 3000)    │     │ (src/bridge.py)  │
└─────────────────┘     └──────────────────┘
```

## Installation

### Prerequisites

- Python 3.10+
- Node.js 18+ (for React client)
- [uv](https://github.com/astral-sh/uv) package manager

### Setup

1. **Install Python dependencies**:
   ```bash
   uv pip install -r requirements.txt
   ```

2. **Configure API key**:
   Edit `.env` and add your Anthropic API key:
   ```bash
   API_KEY="your-anthropic-api-key-here"
   MODEL_NAME="claude-sonnet-4-20250514"
   ```

3. **Install React client** (optional):
   ```bash
   cd src/client
   npm install
   ```

## Usage

### Option 1: Claude Desktop Integration (Recommended)

1. **Add to Claude Desktop config**:
   
   Add the server configuration to your Claude Desktop config file:
   - macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`

   ```json
   {
     "mcpServers": {
       "code-completion": {
         "command": "uv",
         "args": [
           "run",
           "/absolute/path/to/src/server.py",
           "--transport=stdio"
         ]
       }
     }
   }
   ```

2. **Restart Claude Desktop**

3. **Use the tools** in Claude:
   - "Use the complete_code tool to suggest how to implement this function"
   - "Use debug_code to analyze this error"
   - "Use suggest_improvements to refactor this code"

### Option 2: React Testing Dashboard

1. **Start the HTTP bridge**:
   ```bash
   python src/bridge.py
   ```

2. **Start the React client** (in another terminal):
   ```bash
   cd src/client
   npm start
   ```

3. **Open browser**: Navigate to `http://localhost:3000`

4. **Test the tools**:
   - Enter Python code in the editor
   - Use the tabs to test completion, debugging, or improvements
   - Results appear in real-time

### Option 3: Direct Server Usage

**stdio mode** (for integration):
```bash
python src/server.py --transport=stdio
```

**HTTP mode** (for web clients):
```bash
python src/server.py --transport=http --host=0.0.0.0 --port=8000
```

## Project Structure

```
mcp_for_code_completion/
├── .env                      # API configuration
├── .gitignore               # Git ignore rules
├── requirements.txt         # Python dependencies
├── pyproject.toml          # uv configuration
├── claude_desktop_config.json  # Claude Desktop setup example
├── src/
│   ├── server.py           # Main MCP server
│   ├── logging_config.py   # Logging setup
│   ├── extractor.py        # AST snippet extractor
│   ├── cache.py            # Lazy cache system
│   ├── analyzer.py         # Dependency analysis & ranking
│   ├── budget.py           # Token budget manager
│   ├── llm_client.py       # Claude API client
│   ├── bridge.py           # HTTP/WebSocket bridge
│   └── client/             # React testing dashboard
│       ├── package.json
│       ├── public/
│       └── src/
│           ├── App.js      # Main React component
│           ├── App.css     # Styles
│           └── index.js    # Entry point
└── logs/                   # Log files (auto-created)
```

## How It Works

1. **Context Building**:
   - Extracts functions/classes from current file using AST
   - Analyzes imports to find related files
   - Ranks snippets by relevance (proximity, calls, references)

2. **Token Management**:
   - Allocates tokens: 500 (system) + 3000 (current file) + 1000 (completion) + remainder (imports)
   - Intelligently truncates snippets to fit budget
   - Preserves signatures and docstrings

3. **Caching**:
   - Computes SHA256 hash on cache access
   - Validates freshness before returning cached data
   - Two-tier: in-memory LRU + persistent disk

4. **API Interaction**:
   - Calls Claude Sonnet 4.5 with formatted context
   - Exponential backoff retry (3 attempts)
   - Falls back to cached results on failure

## Configuration Options

### Server Arguments

```bash
python src/server.py --help

Options:
  --transport {stdio,http}  Transport protocol (default: stdio)
  --host HOST              HTTP host (default: 0.0.0.0)
  --port PORT              HTTP port (default: 8000)
  --cache-dir DIR          Cache directory (default: .mcp_cache)
  --max-tokens N           Token budget (default: 8000)
  --log-level LEVEL        Logging level (default: INFO)
```

### Environment Variables

- `API_KEY`: Anthropic API key (required)
- `MODEL_NAME`: Claude model name (default: claude-sonnet-4-20250514)

## Development

### Running Tests
```bash
pytest
```

### View Logs
```bash
tail -f logs/mcp_server.log
```

### Clear Cache
```bash
rm -rf .mcp_cache/
```

## Troubleshooting

**"API_KEY not found"**:
- Ensure `.env` file exists and contains `API_KEY="your-key"`

**"Import not resolved"**:
- Check that imported files are in the workspace
- Verify workspace root detection (looks for `.git` directory)

**"Token budget exceeded"**:
- Reduce `--max-tokens` or simplify code context
- Cache helps reduce repeated parsing overhead

**Bridge connection fails**:
- Ensure port 8001 is not in use
- Check if uv is installed: `uv --version`

## License

MIT

## Contributing

Contributions welcome! Please open an issue or PR.
