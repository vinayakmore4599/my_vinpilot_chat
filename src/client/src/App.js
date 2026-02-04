import React, { useState, useEffect, useRef } from 'react';
import Editor from '@monaco-editor/react';
import './App.css';

function App() {
  const [ws, setWs] = useState(null);
  const [connected, setConnected] = useState(false);
  const [code, setCode] = useState('# Enter your Python code here\n\ndef example_function():\n    pass\n');
  const [filePath, setFilePath] = useState('/tmp/test.py');
  const [activeTab, setActiveTab] = useState('complete');
  const [results, setResults] = useState({
    complete: '',
    debug: '',
    improve: ''
  });
  const [query, setQuery] = useState('');
  const [errorMessage, setErrorMessage] = useState('');
  const [focusArea, setFocusArea] = useState('');
  const [loading, setLoading] = useState(false);
  const requestIdRef = useRef(1);

  // Connect to WebSocket bridge
  useEffect(() => {
    const websocket = new WebSocket('ws://localhost:8001/mcp');

    websocket.onopen = () => {
      console.log('WebSocket connected');
      setConnected(true);
      
      // Send initialize request
      const initRequest = {
        jsonrpc: '2.0',
        method: 'initialize',
        params: {
          protocolVersion: '2024-11-05',
          capabilities: {},
          clientInfo: {
            name: 'React Test Client',
            version: '0.1.0'
          }
        },
        id: requestIdRef.current++
      };
      websocket.send(JSON.stringify(initRequest));
    };

    websocket.onclose = () => {
      console.log('WebSocket disconnected');
      setConnected(false);
    };

    websocket.onerror = (error) => {
      console.error('WebSocket error:', error);
      setConnected(false);
    };

    websocket.onmessage = (event) => {
      try {
        const response = JSON.parse(event.data);
        console.log('Received:', response);
        
        if (response.error) {
          alert(`Error: ${response.error.message}`);
          setLoading(false);
          return;
        }

        // Handle tool call responses
        if (response.result && response.result.content) {
          const content = response.result.content[0].text;
          
          // Determine which result to update based on the request
          if (content.includes('# Code Completion')) {
            setResults(prev => ({ ...prev, complete: content }));
          } else if (content.includes('# Debug Analysis')) {
            setResults(prev => ({ ...prev, debug: content }));
          } else if (content.includes('# Code Improvement')) {
            setResults(prev => ({ ...prev, improve: content }));
          }
          
          setLoading(false);
        }
      } catch (err) {
        console.error('Error parsing message:', err);
      }
    };

    setWs(websocket);

    return () => {
      if (websocket.readyState === WebSocket.OPEN) {
        websocket.close();
      }
    };
  }, []);

  const callTool = (toolName, args) => {
    if (!ws || !connected) {
      alert('Not connected to server');
      return;
    }

    setLoading(true);

    const request = {
      jsonrpc: '2.0',
      method: 'tools/call',
      params: {
        name: toolName,
        arguments: args
      },
      id: requestIdRef.current++
    };

    console.log('Sending:', request);
    ws.send(JSON.stringify(request));
  };

  const handleCompleteCode = () => {
    if (!query.trim()) {
      alert('Please enter a completion query');
      return;
    }

    callTool('complete_code', {
      file_path: filePath,
      query: query,
      cursor_line: 1
    });
  };

  const handleDebugCode = () => {
    if (!errorMessage.trim()) {
      alert('Please enter an error message');
      return;
    }

    callTool('debug_code', {
      file_path: filePath,
      error_message: errorMessage,
      cursor_line: 1
    });
  };

  const handleSuggestImprovements = () => {
    callTool('suggest_improvements', {
      file_path: filePath,
      focus_area: focusArea || undefined,
      cursor_line: 1
    });
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>🤖 MCP Code Completion</h1>
        <div className="status">
          Status: <span className={connected ? 'connected' : 'disconnected'}>
            {connected ? '🟢 Connected' : '🔴 Disconnected'}
          </span>
        </div>
      </header>

      <div className="container">
        <div className="editor-panel">
          <div className="panel-header">
            <h2>Code Editor</h2>
            <input
              type="text"
              value={filePath}
              onChange={(e) => setFilePath(e.target.value)}
              placeholder="File path"
              className="file-path-input"
            />
          </div>
          <Editor
            height="500px"
            defaultLanguage="python"
            theme="vs-dark"
            value={code}
            onChange={(value) => setCode(value || '')}
            options={{
              minimap: { enabled: false },
              fontSize: 14,
              lineNumbers: 'on',
              scrollBeyondLastLine: false,
              automaticLayout: true,
            }}
          />
        </div>

        <div className="tools-panel">
          <div className="tabs">
            <button
              className={activeTab === 'complete' ? 'tab active' : 'tab'}
              onClick={() => setActiveTab('complete')}
            >
              Complete Code
            </button>
            <button
              className={activeTab === 'debug' ? 'tab active' : 'tab'}
              onClick={() => setActiveTab('debug')}
            >
              Debug Code
            </button>
            <button
              className={activeTab === 'improve' ? 'tab active' : 'tab'}
              onClick={() => setActiveTab('improve')}
            >
              Suggest Improvements
            </button>
          </div>

          <div className="tool-content">
            {activeTab === 'complete' && (
              <div className="tool-section">
                <h3>Code Completion</h3>
                <textarea
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Enter what you want to complete (e.g., 'complete this function to add two numbers')"
                  rows={3}
                />
                <button onClick={handleCompleteCode} disabled={loading}>
                  {loading ? 'Processing...' : 'Get Completion'}
                </button>
                <div className="result">
                  <pre>{results.complete || 'Results will appear here...'}</pre>
                </div>
              </div>
            )}

            {activeTab === 'debug' && (
              <div className="tool-section">
                <h3>Debug Code</h3>
                <textarea
                  value={errorMessage}
                  onChange={(e) => setErrorMessage(e.target.value)}
                  placeholder="Describe the error or paste error message"
                  rows={3}
                />
                <button onClick={handleDebugCode} disabled={loading}>
                  {loading ? 'Analyzing...' : 'Debug'}
                </button>
                <div className="result">
                  <pre>{results.debug || 'Analysis will appear here...'}</pre>
                </div>
              </div>
            )}

            {activeTab === 'improve' && (
              <div className="tool-section">
                <h3>Suggest Improvements</h3>
                <input
                  type="text"
                  value={focusArea}
                  onChange={(e) => setFocusArea(e.target.value)}
                  placeholder="Focus area (optional, e.g., 'performance', 'readability')"
                />
                <button onClick={handleSuggestImprovements} disabled={loading}>
                  {loading ? 'Analyzing...' : 'Get Suggestions'}
                </button>
                <div className="result">
                  <pre>{results.improve || 'Suggestions will appear here...'}</pre>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;
