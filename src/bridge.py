"""
HTTP/WebSocket bridge for React frontend.
Wraps stdio MCP server subprocess and provides WebSocket interface.
"""

import asyncio
import json
import subprocess
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from logging_config import setup_logging, get_logger

logger = get_logger('bridge')

app = FastAPI(title="MCP Bridge Server")

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class StdioMCPBridge:
    """Bridge between WebSocket and stdio MCP server subprocess."""
    
    def __init__(self, server_command: list[str]):
        """
        Initialize bridge.
        
        Args:
            server_command: Command to start stdio MCP server
        """
        self.command = server_command
        self.process: Optional[asyncio.subprocess.Process] = None
        self.restart_count = 0
        self.max_restarts = 5
        logger.info(f"Initialized bridge with command: {' '.join(server_command)}")
    
    async def start(self) -> None:
        """Start the stdio MCP server as subprocess."""
        try:
            self.process = await asyncio.create_subprocess_exec(
                *self.command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            logger.info(f"Started MCP server subprocess (PID: {self.process.pid})")
        except Exception as e:
            logger.error(f"Failed to start MCP server: {e}")
            raise
    
    async def send_request(self, request: dict) -> dict:
        """
        Send JSON-RPC request to stdio server.
        
        Args:
            request: JSON-RPC request dict
            
        Returns:
            JSON-RPC response dict
        """
        if not self.process or self.process.returncode is not None:
            # Process died - try to restart
            logger.warning("MCP server process not running, attempting restart")
            await self.restart()
        
        try:
            # Send request to stdin
            request_json = json.dumps(request) + "\n"
            self.process.stdin.write(request_json.encode())
            await self.process.stdin.drain()
            
            logger.debug(f"Sent request: {request.get('method', 'unknown')}")
            
            # Read response from stdout
            response_line = await self.process.stdout.readline()
            
            if not response_line:
                raise Exception("No response from MCP server")
            
            response = json.loads(response_line.decode())
            logger.debug(f"Received response for: {request.get('method', 'unknown')}")
            
            return response
        
        except Exception as e:
            logger.error(f"Error communicating with MCP server: {e}")
            
            # Try to read stderr for error details
            if self.process and self.process.stderr:
                try:
                    stderr = await asyncio.wait_for(
                        self.process.stderr.read(1024),
                        timeout=0.5
                    )
                    if stderr:
                        logger.error(f"MCP server stderr: {stderr.decode()}")
                except asyncio.TimeoutError:
                    pass
            
            return {
                "jsonrpc": "2.0",
                "id": request.get("id"),
                "error": {
                    "code": -32000,
                    "message": f"Bridge error: {str(e)}"
                }
            }
    
    async def restart(self) -> None:
        """Restart the MCP server subprocess."""
        if self.restart_count >= self.max_restarts:
            logger.error(f"Max restarts ({self.max_restarts}) reached, giving up")
            raise Exception("MCP server repeatedly crashing")
        
        self.restart_count += 1
        logger.info(f"Restarting MCP server (attempt {self.restart_count})")
        
        # Terminate old process if still running
        if self.process and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                self.process.kill()
        
        # Start new process
        await self.start()
    
    async def shutdown(self) -> None:
        """Shutdown the MCP server subprocess."""
        if self.process and self.process.returncode is None:
            logger.info("Shutting down MCP server subprocess")
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                logger.warning("MCP server didn't terminate gracefully, killing")
                self.process.kill()


# Global bridge instance
bridge: Optional[StdioMCPBridge] = None


@app.on_event("startup")
async def startup():
    """Initialize bridge on startup."""
    global bridge
    
    # Setup logging
    setup_logging(log_level="DEBUG", enable_file=False)
    
    # Determine server path
    server_path = Path(__file__).parent / "server.py"
    
    # Initialize and start bridge
    bridge = StdioMCPBridge(["uv", "run", str(server_path), "--transport=stdio"])
    await bridge.start()
    
    logger.info("Bridge server started")


@app.on_event("shutdown")
async def shutdown():
    """Cleanup on shutdown."""
    global bridge
    if bridge:
        await bridge.shutdown()
    logger.info("Bridge server shut down")


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "status": "running",
        "bridge": "MCP WebSocket Bridge",
        "mcp_server": "running" if bridge and bridge.process else "stopped"
    }


@app.websocket("/mcp")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for React frontend.
    
    Forwards JSON-RPC messages between WebSocket and stdio MCP server.
    """
    await websocket.accept()
    logger.info("WebSocket client connected")
    
    try:
        while True:
            # Receive from React frontend
            data = await websocket.receive_text()
            
            try:
                request = json.loads(data)
                logger.debug(f"WebSocket received: {request.get('method', 'unknown')}")
                
                # Forward to stdio MCP server
                response = await bridge.send_request(request)
                
                # Send back to React frontend
                await websocket.send_text(json.dumps(response))
                logger.debug(f"WebSocket sent response for: {request.get('method', 'unknown')}")
            
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON from WebSocket: {e}")
                error_response = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {
                        "code": -32700,
                        "message": "Parse error: Invalid JSON"
                    }
                }
                await websocket.send_text(json.dumps(error_response))
    
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}", exc_info=True)
        try:
            await websocket.close()
        except:
            pass


def main():
    """Run the bridge server."""
    print("Starting MCP Bridge Server...")
    print("WebSocket endpoint: ws://localhost:8001/mcp")
    print("Health check: http://localhost:8001/")
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8001,
        log_level="info"
    )


if __name__ == "__main__":
    main()
