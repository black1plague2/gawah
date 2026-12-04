# Route Gemini Live through an ADK server proxy

The factory conversation can trigger writes, so one FastAPI WebSocket proxies audio to an ADK Live agent and keeps tools and save guards on the server. Browser tokens would expose another authentication path and move authority away from the guarded write path; the server uses Vertex AI with Application Default Credentials (ADC), and the browser receives no Google credentials.
