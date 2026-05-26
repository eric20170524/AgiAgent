import { useState, useEffect, useRef, useCallback } from 'react';
import { AgentResponse, AgentStatus } from '../types';
import { toCamelCase, toSnakeCase } from '../utils/caseConverter';
import { useLanguage } from '../contexts/LanguageContext';

const getWsUrl = () => {
  if ((import.meta as any).env.VITE_WS_URL) {
    return (import.meta as any).env.VITE_WS_URL;
  }
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  // Use the standard API path directly
  const basePath = '/api-agentMate/v1/agent/ws';
  return `${protocol}//${window.location.host}${basePath}`;
};
const WS_URL = getWsUrl();

export interface UseAgentSocketReturn {
  status: AgentStatus;
  text: string | null;
  audio: string | null;
  emotion: string;
  payload: any;
  rawEvent: any;
  connect: (agentId: string) => void;
  disconnect: () => void;
  sendMessage: (query: string, history?: any[], sessionId?: string) => void;
  sendVisitorInput: (content: string, intentOverride?: string, sessionId?: string) => void;
  isConnected: boolean;
}

export const useAgentSocket = (onMessage?: (response: any) => void): UseAgentSocketReturn => {
  const { language } = useLanguage();
  const [status, setStatus] = useState<AgentStatus>('idle');
  const [text, setText] = useState<string | null>(null);
  const [audio, setAudio] = useState<string | null>(null);
  const [emotion, setEmotion] = useState<string>('neutral');
  const [payload, setPayload] = useState<any>(null);
  const [rawEvent, setRawEvent] = useState<any>(null);
  const [isConnected, setIsConnected] = useState<boolean>(false);
  
  const socketRef = useRef<WebSocket | null>(null);
  const agentIdRef = useRef<string | null>(null);
  const onMessageRef = useRef(onMessage);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pingIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const reconnectAttemptRef = useRef<number>(0);
  const maxReconnectAttempts = 5;

  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  const connect = useCallback((agentId: string) => {
    if (socketRef.current) {
      // If we are already connecting/connected to the same agent, skip
      if (agentIdRef.current === agentId && (socketRef.current.readyState === WebSocket.OPEN || socketRef.current.readyState === WebSocket.CONNECTING)) {
        return;
      }
      socketRef.current.close();
    }

    agentIdRef.current = agentId;
    const token = localStorage.getItem('agentmate_token');
    const wsUrl = `${WS_URL}/${agentId}${token ? `?token=${token}` : ''}`;
    console.log(`Connecting to WebSocket: ${wsUrl}`);
    
    const socket = new WebSocket(wsUrl);
    socketRef.current = socket;

    socket.onopen = () => {
      if (socketRef.current !== socket) return;
      console.log('WebSocket Connected');
      setIsConnected(true);
      setStatus('idle');
      reconnectAttemptRef.current = 0;
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
        reconnectTimeoutRef.current = null;
      }
      
      pingIntervalRef.current = setInterval(() => {
        if (socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ event: 'ping' }));
        }
      }, 25000);
    };

    socket.onmessage = (event) => {
      if (socketRef.current !== socket) return;
      try {
        const rawData = JSON.parse(event.data);
        const response: any = toCamelCase(rawData);
        
        if (response.event === 'pong') return;
        console.log('WebSocket Message:', response);
        
        setRawEvent(response);

        if (response.event === 'avatarResponse' || response.event === 'avatar_response') {
          if (response.payload?.expression) setEmotion(response.payload.expression);
          if (response.payload?.textReply) setText(response.payload.textReply);
          const audioData = response.payload?.audioStreamUrl || response.audio;
          if (audioData) setAudio(audioData);
        }

        if (response.status) {
          setStatus(response.status);
        }

        if (response.text !== undefined && !response.event) {
          setText(response.text);
        }
        if (response.audio !== undefined && !response.event) {
          setAudio(response.audio);
        }
        if (response.emotion !== undefined && !response.event) {
          setEmotion(response.emotion);
        }
        
        if (response.payload !== undefined && !response.event) {
          setPayload(response.payload);
        }

        if (onMessageRef.current) {
            onMessageRef.current(response);
        }
        
      } catch (error) {
        console.error('Error parsing WebSocket message:', error);
      }
    };

    socket.onclose = (event) => {
      if (socketRef.current !== socket) return;
      console.log('WebSocket Disconnected', event.reason);
      setIsConnected(false);
      socketRef.current = null;
      if (pingIntervalRef.current) {
        clearInterval(pingIntervalRef.current);
        pingIntervalRef.current = null;
      }

      // Only attempt to reconnect if it wasn't a clean close (intentional disconnect)
      // and we have an agentId to reconnect to.
      if (!event.wasClean && agentIdRef.current && reconnectAttemptRef.current < maxReconnectAttempts) {
        const delay = Math.min(1000 * Math.pow(2, reconnectAttemptRef.current), 10000);
        console.log(`Reconnecting in ${delay}ms (Attempt ${reconnectAttemptRef.current + 1}/${maxReconnectAttempts})...`);
        
        reconnectTimeoutRef.current = setTimeout(() => {
          reconnectAttemptRef.current += 1;
          if (agentIdRef.current) connect(agentIdRef.current);
        }, delay);
      }
    };

    socket.onerror = (error) => {
      if (socketRef.current !== socket) return;
      console.error('WebSocket Error:', error);
      setStatus('error');
    };

  }, []);

  const disconnect = useCallback(() => {
    agentIdRef.current = null; // Clear agentId to stop reconnection loop
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }
    if (pingIntervalRef.current) {
      clearInterval(pingIntervalRef.current);
      pingIntervalRef.current = null;
    }
    if (socketRef.current) {
      socketRef.current.close();
      socketRef.current = null;
    }
    setIsConnected(false);
  }, []);

  const sendMessage = useCallback((query: string, history: any[] = [], sessionId?: string) => {
    if (socketRef.current && socketRef.current.readyState === WebSocket.OPEN) {
      const message = {
        query,
        history,
        sessionId: sessionId,
        lang: language,
        // no modelId, use backend default
      };
      socketRef.current.send(JSON.stringify(toSnakeCase(message)));
      setStatus('thinking'); // Optimistic update
    } else {
      console.error('WebSocket is not connected');
    }
  }, [language]);

  const sendVisitorInput = useCallback((content: string, intentOverride?: string, sessionId?: string) => {
    if (socketRef.current && socketRef.current.readyState === WebSocket.OPEN) {
      const message = {
        event: "visitorInput",
        sessionId: sessionId,
        lang: language,
        payload: {
          content,
          intentOverride
        }
      };
      socketRef.current.send(JSON.stringify(toSnakeCase(message)));
      setStatus('thinking'); // Optimistic update
    } else {
      console.error('WebSocket is not connected');
    }
  }, [language]);

  useEffect(() => {
    return () => {
      disconnect();
    };
  }, [disconnect]);

  return {
    status,
    text,
    audio,
    emotion,
    payload,
    rawEvent,
    connect,
    disconnect,
    sendMessage,
    sendVisitorInput,
    isConnected
  };
};
