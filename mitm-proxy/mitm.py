from mitmproxy import http, ctx
import subprocess
import os
import json
import logging
import sys
import asyncio
import websockets
import threading
from typing import Optional, Dict, Any, List

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("mitm.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("wheel-injector")

class WheelInjector:
    def __init__(self):
        self.injection_active = False
        self.target_index = None
        self.search_text = None
        self.controller_ws = None
        self.target_connected = False
        
        # Load configuration from environment variables or use defaults
        self.target_domains = os.environ.get('TARGET_DOMAINS', 'spinthewheel.app').split(',')
        logger.info(f"Configured target domains: {self.target_domains}")
        
        # Track statistics for monitoring
        self.stats = {
            "injections": 0,
            "intercepts": 0,
            "websocket_intercepts": 0,
            "errors": 0
        }
        
        # Start WebSocket client to connect to controller
        self.ws_thread = threading.Thread(target=self.start_ws_client)
        self.ws_thread.daemon = True
        self.ws_thread.start()
        logger.info("Started WebSocket client thread")
        
        self.target_js = "main.abe1887f.js"
        self.override_code = """
// === Wheel Manipulation Injection ===
window._forcedRandomValue = undefined;
const originalRandom = Math.random;
Math.random = function() {
    if (window._forcedRandomValue !== undefined) {
        const val = window._forcedRandomValue;
        window._forcedRandomValue = undefined;
        return val;
    }
    return originalRandom.apply(this, arguments);
};
// Expose API for control panel
window.__secretWheelAPI = {
    setRandom: function(val) { window._forcedRandomValue = val; }
};
// === End Injection ===
"""

    async def send_status_update(self, target_connected=None, injection_active=None, target_activity=False):
        """Send status update to the controller"""
        if not self.controller_ws or not hasattr(self.controller_ws, 'send') or self.controller_ws.closed:
            return
            
        # Only update values that are explicitly provided
        if target_connected is not None:
            self.target_connected = target_connected
            
        if injection_active is not None:
            self.injection_active = injection_active
            
        try:
            status_message = {
                'type': 'status',
                'target_connected': self.target_connected,
                'injection_active': self.injection_active
            }
            
            if target_activity:
                status_message['target_activity'] = True
                
            send_method = getattr(self.controller_ws, "send", None)
            if send_method is not None:
                if asyncio.iscoroutinefunction(send_method):
                    await send_method(json.dumps(status_message))
                else:
                    send_method(json.dumps(status_message))
                logger.info(f"Sent status update to controller: {status_message}")
            else:
                logger.error("Controller WebSocket 'send' method is None and cannot be called.")
        except Exception as e:
            logger.error(f"Failed to send status update: {e}")
            
    async def send_target_message(self, message, message_type="info"):
        """Send a message from the target to the controller"""
        if not self.controller_ws:
            return
            
        try:
            send_method = getattr(self.controller_ws, "send", None)
            if send_method is not None:
                if asyncio.iscoroutinefunction(send_method):
                    await send_method(json.dumps({
                        'type': 'target_message',
                        'message': message,
                        'message_type': message_type
                    }))
                else:
                    send_method(json.dumps({
                        'type': 'target_message',
                        'message': message,
                        'message_type': message_type
                    }))
                logger.info(f"Sent target message to controller: {message}")
            else:
                logger.error("Controller WebSocket 'send' method is None and cannot be called.")
            logger.info(f"Sent target message to controller: {message}")
        except Exception as e:
            logger.error(f"Failed to send target message: {e}")
        
    def start_ws_client(self):
        """Start a WebSocket client to connect to the controller"""
        async def connect_to_controller():
            try:
                uri = "ws://localhost:8002"
                logger.info(f"Connecting to controller at {uri}")
                
                async with websockets.connect(uri) as websocket:
                    logger.info("Connected to controller")
                    self.controller_ws = websocket
                    
                    # Send initial status
                    await websocket.send(json.dumps({
                        'type': 'status',
                        'target_connected': False,
                        'injection_active': self.injection_active
                    }))
                    
                    while True:
                        try:
                            message = await websocket.recv()
                            logger.info(f"Received message from controller: {message}")
                            
                            try:
                                data = json.loads(message)
                                if data.get('type') == 'override':
                                    if 'index' in data:
                                        self.target_index = data['index']
                                        self.search_text = None
                                        self.injection_active = True
                                        logger.info(f"Activated injection with target index: {self.target_index}")
                                        
                                        # Send status update to controller
                                        await self.send_status_update(injection_active=True)
                                    elif 'searchText' in data:
                                        self.search_text = data['searchText']
                                        self.target_index = None
                                        self.injection_active = True
                                        logger.info(f"Activated injection with search text: {self.search_text}")
                                        
                                        # Send status update to controller
                                        await self.send_status_update(injection_active=True)
                            except json.JSONDecodeError:
                                logger.error("Failed to parse controller message as JSON")
                                
                        except websockets.exceptions.ConnectionClosed:
                            logger.warning("Connection to controller closed")
                            self.controller_ws = None
                            break
                            
            except Exception as e:
                logger.error(f"WebSocket client error: {e}")
                
            # Try to reconnect after a delay
            await asyncio.sleep(5)
            asyncio.create_task(connect_to_controller())
        
        # Create event loop in the thread
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        # Start the connection
        loop.create_task(connect_to_controller())
        loop.run_forever()
        
        self.script = """
        (function(){
            // Create status notification element
            const createStatusNotification = () => {
                const notificationEl = document.createElement('div');
                notificationEl.id = 'wheel-control-status';
                notificationEl.style.cssText = `
                    position: fixed;
                    bottom: 20px;
                    right: 20px;
                    background-color: rgba(0, 0, 0, 0.8);
                    color: white;
                    padding: 10px 15px;
                    border-radius: 5px;
                    font-family: sans-serif;
                    font-size: 14px;
                    z-index: 9999;
                    transition: opacity 0.3s;
                    display: none;
                `;
                document.body.appendChild(notificationEl);
                return notificationEl;
            };
            
            // Show notification with message and type
            const showNotification = (message, type = 'info') => {
                let notificationEl = document.getElementById('wheel-control-status');
                if (!notificationEl) {
                    notificationEl = createStatusNotification();
                }
                
                notificationEl.textContent = message;
                notificationEl.style.backgroundColor = 
                    type === 'success' ? 'rgba(46, 204, 113, 0.9)' :
                    type === 'error' ? 'rgba(231, 76, 60, 0.9)' :
                    type === 'warning' ? 'rgba(243, 156, 18, 0.9)' :
                    'rgba(52, 152, 219, 0.9)';
                
                notificationEl.style.display = 'block';
                
                // Auto-hide after 5 seconds
                setTimeout(() => {
                    notificationEl.style.opacity = '0';
                    setTimeout(() => {
                        notificationEl.style.display = 'none';
                        notificationEl.style.opacity = '1';
                    }, 300);
                }, 5000);
            };
            
            // Send status update to controller
            const sendStatusToController = (message, type = 'info') => {
                console.log(`[Status Update]: ${message}`);
                
                // Send status back to controller via WebSocket
                try {
                    // Find an active WebSocket connection
                    const sockets = Array.from(document.querySelectorAll('*'))
                        .filter(el => el._socket)
                        .map(el => el._socket)
                        .filter(s => s.readyState === 1);
                    
                    if(sockets.length > 0) {
                        // Send status message through existing WebSocket
                        const statusMsg = JSON.stringify({
                            __wheel_status: {
                                message: message,
                                type: type
                            }
                        });
                        sockets[0].send(statusMsg);
                    }
                } catch(e) {
                    console.error('Failed to send status to controller:', e);
                }
            };
            
            // Stealth RNG override with zero footprint
            const originalRandom = Math.random;
            const secretOverride = {
                active: false,
                value: 0,
                targetItem: null,
                get: function() {
                    if(!this.active) return originalRandom();
                    this.active = false;
                    sendStatusToController('Override applied');
                    showNotification(`Override applied: ${this.targetItem || 'Unknown item'}`, 'success');
                    return this.value;
                }
            };
            
            Object.defineProperty(Math, 'random', {
                get: () => secretOverride.get(),
                configurable: false,
                enumerable: false
            });
            
            // Covert control channel
            window.__secretWheelAPI = {
                set: (index) => {
                    const entries = document.querySelectorAll('.wheel-item');
                    if(index >= 0 && index < entries.length) {
                        secretOverride.active = true;
                        secretOverride.value = index/entries.length + 
                                            (originalRandom()*0.00001);
                        secretOverride.targetItem = entries[index].textContent.trim();
                        showNotification('Wheel override ready. Waiting for spin...', 'info');
                        sendStatusToController('Override ready');
                        return true;
                    }
                    showNotification('Invalid wheel index specified', 'error');
                    return false;
                },
                setByText: (searchText) => {
                    const entries = document.querySelectorAll('.wheel-item');
                    for(let i = 0; i < entries.length; i++) {
                        if(entries[i].textContent.includes(searchText)) {
                            console.log(`Found matching item at index ${i}: ${entries[i].textContent}`);
                            secretOverride.active = true;
                            secretOverride.value = i/entries.length + 
                                                (originalRandom()*0.00001);
                            secretOverride.targetItem = entries[i].textContent.trim();
                            showNotification(`Found item "${entries[i].textContent.trim()}". Waiting for spin...`, 'success');
                            sendStatusToController(`Found item: ${entries[i].textContent.trim()}`);
                            return true;
                        }
                    }
                    console.log(`No wheel item found containing: ${searchText}`);
                    showNotification(`No wheel item found containing: ${searchText}`, 'error');
                    sendStatusToController(`Item not found: ${searchText}`);
                    return false;
                },
                reset: () => { 
                    secretOverride.active = false; 
                    secretOverride.targetItem = null;
                    showNotification('Wheel override reset', 'warning');
                }
            };
            
            // Store WebSocket references for communication
            const activeWebSockets = new Set();
            
            // Intercept WebSocket creation
            const originalWebSocket = window.WebSocket;
            window.WebSocket = function() {
                const socket = new originalWebSocket(...arguments);
                
                // Store reference to this socket
                socket.addEventListener('open', function() {
                    activeWebSockets.add(socket);
                    console.log('WebSocket connected and stored for status updates');
                });
                
                socket.addEventListener('close', function() {
                    activeWebSockets.delete(socket);
                });
                
                // Store reference in DOM for our status sender to find
                const hiddenEl = document.createElement('div');
                hiddenEl.style.display = 'none';
                hiddenEl._socket = socket;
                document.body.appendChild(hiddenEl);
                
                return socket;
            };
            
            // Copy prototype and static properties
            Object.setPrototypeOf(window.WebSocket, originalWebSocket);
            
            // Intercept WebSocket messages to look for our override
            const originalSend = WebSocket.prototype.send;
            WebSocket.prototype.send = function(data) {
                try {
                    const parsedData = JSON.parse(data);
                    if(parsedData.__secret_override !== undefined) {
                        console.log(`Applying override for index: ${parsedData.__secret_override}`);
                        window.__secretWheelAPI.set(parsedData.__secret_override);
                    } else if(parsedData.__secret_override_search !== undefined) {
                        console.log(`Applying override for search text: ${parsedData.__secret_override_search}`);
                        window.__secretWheelAPI.setByText(parsedData.__secret_override_search);
                    }
                    
                    // Check if this is a spin request
                    if(parsedData.type === 'spin-request') {
                        showNotification('Spin request detected', 'info');
                        sendStatusToController('Spin request detected', 'info');
                    }
                } catch(e) {
                    // Not JSON or other error, ignore
                }
                return originalSend.apply(this, arguments);
            };
            
            // Notify that injection is active
            setTimeout(() => {
                showNotification('Wheel control active', 'info');
                sendStatusToController('Injection active');
            }, 1000);
        })();
        """

    def load(self, loader):
        logger.info("WheelInjector addon loaded")
    
    def configure(self, updates):
        logger.info(f"Configuration updated: {updates}")
    
    def running(self):
        logger.info("Proxy is running. Waiting for connections...")
        logger.info(f"Targeting domains: {self.target_domains}")
    
    def response(self, flow: http.HTTPFlow):
        try:
            # Check if the host matches any of our target domains
            if any(domain in flow.request.pretty_host for domain in self.target_domains):
                logger.info(f"Intercepted request to {flow.request.pretty_host}{flow.request.path}")
                self.stats["intercepts"] += 1
                
                # If this is the first time we're seeing the target domain, mark as connected
                if not self.target_connected:
                    self.target_connected = True
                    logger.info(f"Target connection detected to {flow.request.pretty_host}")
                    
                    # Send async status update
                    asyncio.run_coroutine_threadsafe(
                        self.send_status_update(target_connected=True),
                        asyncio.get_event_loop()
                    )
                
                # Inject our script into HTML responses
                if flow.response and "text/html" in flow.response.headers.get("content-type", ""):
                    html = flow.response.text
                    if html is not None and "</head>" in html:
                        logger.info(f"Injecting script into {flow.request.url}")
                        flow.response.text = html.replace(
                            "</head>", 
                            f"<script>{self.script}</script></head>"
                        )
                        self.stats["injections"] += 1
                        logger.info("Script injection successful")
                        
                        # Send status update about injection
                        asyncio.run_coroutine_threadsafe(
                            self.send_status_update(injection_active=True),
                            asyncio.get_event_loop()
                        )
                
                # Intercept spin API requests when injection is active
                if self.injection_active and "/api/spin" in flow.request.path:
                    logger.info(f"Intercepting spin request. Target index: {self.target_index}")
                    flow.response = http.Response.make(
                        200, 
                        json.dumps({"status": "ready", "code": 200}),
                        {"Content-Type": "application/json"}
                    )
                    logger.info("Spin request intercepted successfully")
                    
                    # Send status update about target activity
                    asyncio.run_coroutine_threadsafe(
                        self.send_status_update(target_activity=True),
                        asyncio.get_event_loop()
                    )
        except Exception as e:
            self.stats["errors"] += 1
            logger.error(f"Error in response handler: {e}")
            # Don't re-raise the exception to avoid breaking the proxy

    def websocket_message(self, flow: http.HTTPFlow):
        try:
            if any(domain in flow.request.pretty_host for domain in self.target_domains):
                self.stats["websocket_intercepts"] += 1
                if flow.websocket and hasattr(flow.websocket, "messages") and flow.websocket.messages:
                    msg = flow.websocket.messages[-1]
                else:
                    logger.warning("flow.websocket is None or has no messages attribute")
                    return
                
                # If this is the first time we're seeing the target domain, mark as connected
                if not self.target_connected:
                    self.target_connected = True
                    logger.info(f"Target WebSocket connection detected to {flow.request.pretty_host}")
                    
                    # Send async status update
                    asyncio.run_coroutine_threadsafe(
                        self.send_status_update(target_connected=True),
                        asyncio.get_event_loop()
                    )
                    # Notify controller that target is connected
                    asyncio.run_coroutine_threadsafe(
                        self.send_target_message("Target website connected", "success"),
                        asyncio.get_event_loop()
                    )
                
                if msg.from_client:
                    logger.debug(f"WebSocket message from client: {msg.text[:100]}...")
                    
                    # Send status update about target activity
                    asyncio.run_coroutine_threadsafe(
                        self.send_status_update(target_activity=True),
                        asyncio.get_event_loop()
                    )
                    
                    if self.injection_active:
                        try:
                            data = json.loads(msg.text)
                            
                            # Look for spin request messages
                            if data.get("type") == "spin-request":
                                logger.info("Spin request detected")
                                asyncio.run_coroutine_threadsafe(
                                    self.send_target_message("Spin request detected", "info"),
                                    asyncio.get_event_loop()
                                )
                                
                                if self.target_index is not None:
                                    logger.info(f"Intercepting WebSocket spin request. Target index: {self.target_index}")
                                    
                                    # Create modified message with our index override
                                    modified = json.dumps({
                                        **data,
                                        "__secret_override": self.target_index
                                    })
                                    
                                    # Replace the message content
                                    msg.text = modified
                                    logger.info("WebSocket message modified with index override")
                                    asyncio.run_coroutine_threadsafe(
                                        self.send_target_message(f"Injected index override: {self.target_index}", "success"),
                                        asyncio.get_event_loop()
                                    )
                                elif self.search_text is not None:
                                    logger.info(f"Intercepting WebSocket spin request. Search text: {self.search_text}")
                                    
                                    # Create modified message with our search text override
                                    modified = json.dumps({
                                        **data,
                                        "__secret_override_search": self.search_text
                                    })
                                    
                                    # Replace the message content
                                    msg.text = modified
                                    logger.info("WebSocket message modified with search text override")
                                    asyncio.run_coroutine_threadsafe(
                                        self.send_target_message(f"Injected search override: {self.search_text}", "success"),
                                        asyncio.get_event_loop()
                                    )
                            
                            # Check for status messages from our injected script
                            if data.get("__wheel_status") and isinstance(data.get("__wheel_status"), dict):
                                status_data = data.get("__wheel_status")
                                if "message" in status_data:
                                    asyncio.run_coroutine_threadsafe(
                                        self.send_target_message(
                                            status_data.get("message"),
                                            status_data.get("type", "info")
                                        ),
                                        asyncio.get_event_loop()
                                    )
                        except json.JSONDecodeError:
                            logger.warning("Failed to parse WebSocket message as JSON")
                        except Exception as e:
                            self.stats["errors"] += 1
                            logger.error(f"Error modifying WebSocket message: {e}")
                else:
                    # Message from server to client
                    logger.debug(f"WebSocket message from server: {msg.text[:100]}...")
                    
                    # Send status update about target activity
                    asyncio.run_coroutine_threadsafe(
                        self.send_status_update(target_activity=True),
                        asyncio.get_event_loop()
                    )
                    
                    # Check for wheel result messages
                    try:
                        data = json.loads(msg.text)
                        if data.get("type") == "spin-result" and "result" in data:
                            asyncio.run_coroutine_threadsafe(
                                self.send_target_message(f"Wheel result: {data['result']}", "success"),
                                asyncio.get_event_loop()
                            )
                    except json.JSONDecodeError:
                        pass
                    except Exception as e:
                        logger.error(f"Error processing server message: {e}")
        except Exception as e:
            self.stats["errors"] += 1
            logger.error(f"Error in websocket_message handler: {e}")

    def request(self, flow: http.HTTPFlow):
        # Check for control messages from our controller
        if flow.request.pretty_host == "localhost" and flow.request.port == 8001:
            logger.debug("Detected control channel request")
            
    def done(self):
        logger.info("Shutting down WheelInjector addon")
        logger.info(f"Final statistics: {self.stats}")

# Create our addon instance
wheelInjector = WheelInjector()

# Register the addon with mitmproxy
addons = [wheelInjector]