
export interface Avatar {
  id: string;
  name: string;
  imageUrl: string;
  modelUrl?: string; 
  type: 'live2d' | 'photo';
  style: 'Realistic' | 'Anime' | 'Business' | 'Casual';
  gender?: 'Male' | 'Female' | 'Other';
  tags: string[];
  createdAt?: string;
  updatedAt?: string;
}

export interface Voice {
  id: string;
  name: string;
  tags: string[]; // e.g., "Sweet", "Professional", "Energetic"
  gender: 'Male' | 'Female';
  language: 'en' | 'zh';
  previewUrl: string;
}

export interface AgentConfig {
  id: string;
  name: string;
  description: string;
  avatarId: string;
  voiceId: string;
  systemInstruction: string;
  greeting: string;
  suggestedQuestions: string[];
  status?: 'draft' | 'published';
  isPublic?: boolean;
  linkedNanomateIds?: string[]; // IDs of linked NanoMate devices
  creatorName?: string;
  updatedAt?: string;
}

export interface NanoMateDevice {
  id: string;
  userId: string;
  ownerName?: string;
  deviceName: string;
  pairingPin?: string;
  tags: string[];
  status: 'online' | 'offline' | 'busy';
  pairingStatus: 'pending' | 'paired';
  publicKey?: string;
  lastHeartbeat?: string;
  createdAt: string;
  updatedAt: string;
}

export interface NanoMatePackage {
  id: string;
  moduleType: string;
  platform: string;
  version: string;
  fileUrl: string;
  isEnabled: boolean;
  uploaderId?: string;
  createdAt: string;
  updatedAt: string;
}

export interface Tool {
  id: string;
  name: string;
  description: string;
  entryUrl: string;
  iconUrl?: string;
  isActive: boolean;
}

export interface LLMProvider {
  id: string;
  providerName: string;
  apiKey: string;
  apiBase: string;
  defaultModel: string;
  isActive: boolean;
}

export interface User {
  id: string;
  username: string;
  email?: string;
  phone?: string;
  fullName?: string;
  role: string;
  isActive: boolean;
  createdAt: string;
}

export interface ChatMessage {
  id?: string;
  sessionId?: string;
  role: 'user' | 'model';
  content: string;
  isLeaveMessage?: boolean;
  metadata?: Record<string, any>;
  createdAt?: string;
}

export interface ChatSession {
  id: string;
  agentId: string;
  agentName: string;
  visitor: {
    id: string;
    name: string;
  };
  status: 'active' | 'resolved' | 'needs_attention';
  attentionReason?: 'leave_message' | 'ai_escalation';
  humanTakeover: boolean;
  lastMessage?: string;
  updatedAt: string;
}

export type AgentStatus = 'idle' | 'thinking' | 'speaking' | 'processing' | 'error';

export interface AgentResponse {
  status: AgentStatus;
  text?: string;
  audio?: string; // Base64 encoded audio
  emotion?: string;
  action?: string;
  payload?: any;
}

export interface AppProject {
  id: string;
  name: string;
  description: string;
  imageUrl: string;
  agentId?: string;
  avatarId?: string; 
  voiceId?: string;
  systemInstruction?: string;
  greeting?: string;
  suggestedQuestions?: string[];
  linkedNanomateIds?: string[];
  type: 'live2d' | 'photo';
  modelUrl?: string; 
  version: 'Lite' | 'Pro' | 'SDK';
  status: 'online' | 'offline'; 
  shareUrl?: string;
  creatorName?: string;
  viewCount?: number;
  updatedAt: string;
}
