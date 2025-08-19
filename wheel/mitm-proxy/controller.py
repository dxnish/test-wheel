import asyncio
import websockets
import json
import logging
import sys
import time

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("controller.log"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("wheel-controller")

connected_clients = set()

# Track system status
system_status = {
    "target_connected": False,
    "injection_active": False,
    "last_target_activity": None,
    "last_injection": None
}

# Function to broadcast status updates to all clients
async def broadcast_status():
    if not connected_clients:
        return
        
    status_message = {
        "type": "status_update",
        "target_connected": system_status["target_connected"],
        "injection_active": system_status["injection_active"],
        "last_target_activity": system_status["last_target_activity"],
        "last_injection": system_status["last_injection"]
    }
    
    for client in connected_clients:
        try:
            await client.send(json.dumps(status_message))
        except Exception as e:
            logger.error(f"Failed to send status update: {e}")

# Function to forward target messages to all control panels
async def forward_target_message(message, message_type="info"):
    if not connected_clients:
        return
        
    target_message = {
        "type": "target_message",
        "message": message,
        "message_type": message_type
    }
    
    for client in connected_clients:
        try:
            await client.send(json.dumps(target_message))
        except Exception as e:
            logger.error(f"Failed to forward target message: {e}")


async def handle_connection(websocket):
    client_info = f"{websocket.remote_address[0]}:{websocket.remote_address[1]}"
    logger.info(f"New connection from {client_info}")
    connected_clients.add(websocket)
    
    # Send current status to the new client
    try:
        status_message = {
            "type": "status_update",
            "target_connected": system_status["target_connected"],
            "injection_active": system_status["injection_active"],
            "last_target_activity": system_status["last_target_activity"],
            "last_injection": system_status["last_injection"]
        }
        await websocket.send(json.dumps(status_message))
    except Exception as e:
        logger.error(f"Failed to send initial status to {client_info}: {e}")
    
    try:
        async for message in websocket:
            try:
                data = json.loads(message)
                logger.info(f"Received message from {client_info}: {data}")
                
                if 'type' not in data:
                    logger.warning(f"Message missing 'type' field: {data}")
                    continue
                    
                if data['type'] == 'status':
                    # Handle status updates from MITM proxy
                    logger.info(f"Received status update: {data}")
                    
                    # Update system status
                    if 'target_connected' in data:
                        system_status['target_connected'] = data['target_connected']
                        
                    if 'target_activity' in data:
                        system_status['last_target_activity'] = time.strftime("%H:%M:%S")
                    
                    # Broadcast updated status to all clients
                    await broadcast_status()
                    
                elif data['type'] == 'activate':
                    # Check if we have either index or searchText
                    if 'index' not in data and 'searchText' not in data:
                        logger.warning(f"Activate message missing both 'index' and 'searchText' fields: {data}")
                        await websocket.send(json.dumps({
                            'type': 'error',
                            'message': 'Missing both index and searchText parameters'
                        }))
                        continue
                    
                    # Handle index-based override
                    if 'index' in data:
                        try:
                            index = int(data['index'])
                            logger.info(f"Broadcasting override with index {index}")
                            
                            # Update system status
                            system_status["injection_active"] = True
                            system_status["last_injection"] = time.strftime("%H:%M:%S")
                            
                            # Broadcast to all mitmdump instances
                            broadcast_count = 0
                            for client in connected_clients:
                                try:
                                    await client.send(json.dumps({
                                        'type': 'override',
                                        'index': index
                                    }))
                                    broadcast_count += 1
                                except Exception as e:
                                    logger.error(f"Failed to send to client: {e}")
                            
                            logger.info(f"Broadcast complete. Sent to {broadcast_count} clients")
                            
                            # Confirm to sender
                            await websocket.send(json.dumps({
                                'type': 'confirmation',
                                'message': f'Override set for index: {index}'
                            }))
                            
                            # Broadcast updated status to all clients
                            await broadcast_status()
                        except ValueError:
                            logger.warning(f"Invalid index value: {data['index']}")
                            await websocket.send(json.dumps({
                                'type': 'error',
                                'message': 'Index must be a number'
                            }))
                    
                    # Handle text search-based override
                    elif 'searchText' in data:
                        search_text = data['searchText']
                        logger.info(f"Broadcasting override with search text '{search_text}'")
                        
                        # Update system status
                        system_status["injection_active"] = True
                        system_status["last_injection"] = time.strftime("%H:%M:%S")
                        
                        # Broadcast to all mitmdump instances
                        broadcast_count = 0
                        for client in connected_clients:
                            try:
                                await client.send(json.dumps({
                                    'type': 'override',
                                    'searchText': search_text
                                }))
                                broadcast_count += 1
                            except Exception as e:
                                logger.error(f"Failed to send to client: {e}")
                        
                        logger.info(f"Broadcast complete. Sent to {broadcast_count} clients")
                        
                        # Confirm to sender
                        await websocket.send(json.dumps({
                            'type': 'confirmation',
                            'message': f'Override set for item containing: {search_text}'
                        }))
                        
                        # Broadcast updated status to all clients
                        await broadcast_status()
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON received: {e}")
                try:
                    await websocket.send(json.dumps({
                        'type': 'error',
                        'message': 'Invalid JSON format'
                    }))
                except:
                    pass
            except Exception as e:
                logger.error(f"Error processing message: {e}")
    except websockets.exceptions.ConnectionClosed as e:
        logger.info(f"Connection closed with {client_info}: {e}")
    except Exception as e:
        logger.error(f"Unexpected error with {client_info}: {e}")
    finally:
        connected_clients.remove(websocket)
        logger.info(f"Connection removed for {client_info}. Total connections: {len(connected_clients)}")

async def main():
    try:
        logger.info("Starting WebSocket server on localhost:8002")
        async with websockets.serve(handle_connection, "localhost", 8002):
            logger.info("Server started successfully")
            await asyncio.Future()
    except Exception as e:
        logger.critical(f"Failed to start server: {e}")
        sys.exit(1)

if __name__ == "__main__":
    try:
        print("Starting controller...")
        logger.info("Starting controller...")
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Server shutdown requested")
    except Exception as e:
        print(f"Critical error: {e}")
        logger.critical(f"Unhandled exception: {e}")
    finally:
        logger.info("Server shutdown complete")