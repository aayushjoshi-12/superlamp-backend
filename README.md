# DigitalOcean Droplet NLP Parser


uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000


A powerful NLP-powered API for creating DigitalOcean droplets from natural language input using LangChain, LangGraph, and Groq.

## Features

- **Natural Language Processing**: Extract droplet parameters from conversational input
- **Pydantic Validation**: Robust data validation and type safety
- **FastAPI Integration**: High-performance async API with automatic documentation
- **LangGraph Workflows**: Advanced parameter extraction using graph-based workflows
- **Multiple Extraction Methods**: Both Groq LLM-based and regex-based parameter extraction
- **YAML Configuration**: Flexible configuration management with environment variable overrides
- **Confidence Scoring**: Intelligent confidence assessment for extracted parameters
- **Comprehensive Error Handling**: Detailed error messages and suggestions

## Installation

This project uses `uv` as the package manager. Make sure you have `uv` installed:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env
```

Install dependencies:

```bash
uv sync
```

## Configuration

The application uses `config.yaml` for non-sensitive settings and `.env` for secrets. **Never commit secrets to config.yaml.**

1. Copy the example env file and add your credentials:

```bash
cp .env.example .env
```

2. Edit `.env` and set your API keys:

```bash
# Required
API_TOKEN=your_digitalocean_api_token
GROQ_API_KEY=your_groq_api_key

# For Clerk authentication
CLERK_SECRET_KEY=sk_test_your_clerk_secret_key
CLERK_PUBLISHABLE_KEY=pk_test_your_clerk_publishable_key
CLERK_JWKS_URL=https://your-clerk-instance.clerk.accounts.dev/.well-known/jwks.json
```

Environment variables override any values in `config.yaml`.

### Available Groq Models

- `llama-3.1-8b-instant` (default) - Fast and efficient
- `llama-3.1-70b-versatile` - More capable but slower
- `mixtral-8x7b-32768` - Good balance of speed and capability

## Usage

### Starting the API Server

```bash
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000` with interactive documentation at `http://localhost:8000/docs`.

### API Endpoints

#### 1. Analyze User Input
```http
POST /analyze
Content-Type: application/json

{
  "user_input": "Create a GPU droplet named 'ai-server' in Toronto with Ubuntu 25.04",
  "api_token": "your_digitalocean_token"
}
```

#### 2. Create Droplet
```http
POST /create-droplet?api_token=your_token
Content-Type: application/json

{
  "name": "my-droplet",
  "region": "tor1",
  "size": "gpu-4000adax1-20gb",
  "image": "ubuntu-25-04-x64",
  "ssh_keys": [],
  "backups": false,
  "ipv6": false,
  "monitoring": false,
  "tags": [],
  "user_data": "",
  "vpc_uuid": "27ddf2b0-14f6-4f37-968f-036459687b46"
}
```

#### 3. Analyze and Create (One-step)
```http
POST /analyze-and-create
Content-Type: application/json

{
  "user_input": "Create a GPU droplet named 'ai-server' in Toronto with Ubuntu 25.04",
  "api_token": "your_digitalocean_token"
}
```

```
curl -X POST "http://localhost:8000/create-from-text" \
  -H "Content-Type: application/json" \
  -d '{"user_input": "Create a GPU droplet named test-server in Toronto with Ubuntu 25.04"}'
```


#### 4. Get Available Options
```http
GET /available-options
```

### Example Usage

```python
from src.nlp_parser import DigitalOceanNLPParser

# Initialize parser
parser = DigitalOceanNLPParser()

# Analyze user input
analysis = parser.analyze_user_input(
    "Create a GPU droplet named 'ai-server' in Toronto with Ubuntu 25.04"
)

print(f"Extracted Name: {analysis.extracted_name}")
print(f"Extracted Region: {analysis.extracted_region}")
print(f"Confidence Score: {analysis.confidence_score}")

# Create droplet request if all parameters are available
if not analysis.missing_parameters:
    droplet_request = parser.create_droplet_request(analysis)
    print(f"Generated Request: {droplet_request}")
```

### Running the Example

```bash
uv run python example.py
```

## Supported Parameters

### Regions
- `tor1` - Toronto
- `nyc1` - New York
- `sfo3` - San Francisco
- `ams3` - Amsterdam
- `sgp1` - Singapore
- `lon1` - London
- `fra1` - Frankfurt
- `blr1` - Bangalore

### Sizes
- `gpu-4000adax1-20gb` - GPU instance
- `s-1vcpu-1gb` - Basic 1GB
- `s-1vcpu-2gb` - Basic 2GB
- `s-2vcpu-4gb` - Basic 4GB
- `s-4vcpu-8gb` - Basic 8GB
- `s-8vcpu-16gb` - Basic 16GB

### Images
- `ubuntu-25-04-x64` - Ubuntu 25.04
- `ubuntu-24-04-x64` - Ubuntu 24.04
- `ubuntu-22-04-x64` - Ubuntu 22.04
- `debian-12-x64` - Debian 12
- `centos-9-x64` - CentOS 9

## Natural Language Examples

The parser can understand various natural language inputs:

- "Create a GPU droplet named 'ai-server' in Toronto with Ubuntu 25.04"
- "I need a basic 4GB server in New York called 'web-app'"
- "Set up a large droplet in Singapore with Debian"
- "Create a droplet with GPU in Amsterdam"
- "I want a server" (will prompt for missing parameters)

## Configuration

### OpenAI Integration (Optional)

To use LLM-based parameter extraction, set your OpenAI API key:

```python
parser = DigitalOceanNLPParser(openai_api_key="your_openai_api_key")
```

Without an API key, the parser will use regex-based extraction as a fallback.

## Project Structure

```
python/
├── src/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   ├── models.py            # Pydantic models
│   └── nlp_parser.py        # NLP parsing logic
├── example.py               # Usage examples
├── pyproject.toml           # Project configuration
└── README.md               # This file
```

## Development

### Running Tests

```bash
# Basic example
uv run python example.py

# Groq integration example
uv run python example_groq.py
```

### Adding New Features

1. Update Pydantic models in `src/models.py`
2. Extend NLP parser in `src/nlp_parser.py`
3. Add new endpoints in `src/main.py`
4. Update tests in `example.py`

## License

This project is licensed under the MIT License.
# superlamp-backend
# superlamp-backend
