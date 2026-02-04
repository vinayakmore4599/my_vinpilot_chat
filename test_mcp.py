#!/usr/bin/env python3
"""
Quick test to verify MCP server is working.
This simulates what VS Code does when connecting to the MCP server.
"""

import json
import subprocess
import sys

def test_mcp_server():
    """Test MCP server by sending a simple request."""
    
    print("🔍 Testing MCP server...")
    
    # Start the server
    process = subprocess.Popen(
        ['python3', 'src/server.py'],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd='/Users/vinu__more/Projects/mcp_for_code_completion'
    )
    
    # Send initialization request
    init_request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {
                "name": "test-client",
                "version": "1.0.0"
            }
        }
    }
    
    try:
        # Send request
        print("📤 Sending initialize request...")
        process.stdin.write(json.dumps(init_request) + '\n')
        process.stdin.flush()
        
        # Read response
        print("📥 Waiting for response...")
        response = process.stdout.readline()
        
        if response:
            print("✅ Server responded!")
            data = json.loads(response)
            print(f"Response: {json.dumps(data, indent=2)}")
            
            # List available tools
            list_tools = {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {}
            }
            
            print("\n📤 Requesting available tools...")
            process.stdin.write(json.dumps(list_tools) + '\n')
            process.stdin.flush()
            
            tools_response = process.stdout.readline()
            if tools_response:
                tools_data = json.loads(tools_response)
                print("✅ Available tools:")
                if 'result' in tools_data and 'tools' in tools_data['result']:
                    for tool in tools_data['result']['tools']:
                        print(f"  - {tool['name']}: {tool.get('description', '')}")
                else:
                    print(f"Tools response: {json.dumps(tools_data, indent=2)}")
        else:
            print("❌ No response from server")
            stderr = process.stderr.read()
            if stderr:
                print(f"Stderr: {stderr}")
                
    except Exception as e:
        print(f"❌ Error: {e}")
        stderr = process.stderr.read()
        if stderr:
            print(f"Stderr: {stderr}")
    finally:
        process.terminate()
        process.wait()
        print("\n✅ Test complete!")

if __name__ == '__main__':
    test_mcp_server()
