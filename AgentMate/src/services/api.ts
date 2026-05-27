import { AgentConfig, Avatar, Voice, NanoMateDevice, Tool } from '../types';
import { toCamelCase, toSnakeCase } from '../utils/caseConverter';

// Standard API base URL for production and development.
// We avoid prefixing with BASE_URL to hit the /api-agentMate/ endpoint directly on the same domain.
const API_BASE_URL = '/api-agentMate/v1';

export interface AvatarFilters {
  type?: string;
  style?: string;
  gender?: string;
  tags?: string[];
  search?: string;
}

export interface VoiceFilters {
  language?: string;
  gender?: string;
  style?: string;
  search?: string;
}

// 克隆任务响应接口
export interface VoiceCloneTask {
    id: string;
    status: 'pending' | 'processing' | 'completed' | 'failed';
    progress: number;
    generatedVoiceId?: string;
    generatedVoice?: Voice;
    errorMessage?: string;
    name?: string;
}

interface FetchOptions extends Omit<RequestInit, 'body'> {
  body?: any;
}

/**
 * 通用的 Fetch 包装器，自动处理驼峰和下划线的转换
 */
async function request<T>(endpoint: string, options: FetchOptions = {}): Promise<T> {
  const token = localStorage.getItem('agentmate_token');
  
  let bodyData = options.body;
  const isFormData = bodyData instanceof FormData;
  // Use constructor.name check to avoid issues with different execution contexts if needed,
  // but standard plain object check is usually fine.
  const isPlainObject = bodyData !== null && typeof bodyData === 'object' && !isFormData && !(bodyData instanceof URLSearchParams);

  if (isPlainObject) {
    bodyData = JSON.stringify(toSnakeCase(bodyData));
  }

  const headers: Record<string, string> = isFormData ? {} : {
    'Content-Type': 'application/json',
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    body: bodyData,
    headers: {
      ...headers,
      ...(options.headers as Record<string, string>),
    },
  });

  if (response.status === 401) {
    localStorage.removeItem('agentmate_token');
    // Prevent infinite loop if already on login page
    if (!window.location.hash.includes('/login')) {
      window.location.hash = '/login';
    }
  }

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    throw new Error(errorData.detail || `API Error: ${response.statusText}`);
  }

  const data = await response.json();
  return toCamelCase(data);
}

export const api = {

  /**
   * 获取所有智能体
   */
  getAgents: async (): Promise<AgentConfig[]> => {
    return request<AgentConfig[]>('/agents');
  },

  /**
   * 随机发现已公开的智能体
   */
  getDiscoverAgents: async (limit: number = 6): Promise<AgentConfig[]> => {
    return request<AgentConfig[]>(`/agents/discover?limit=${limit}`);
  },

  /**
   * 获取单个智能体详情
   */
  getAgent: async (id: string): Promise<AgentConfig> => {
    return request<AgentConfig>(`/agents/${id}`);
  },

  /**
   * 创建新智能体
   */
  createAgent: async (agent: Omit<AgentConfig, 'id' | 'updatedAt'>): Promise<AgentConfig> => {
    return request<AgentConfig>('/agents', {
      method: 'POST',
      body: agent,
    });
  },

  /**
   * 更新现有智能体
   */
  updateAgent: async (id: string, agent: Partial<AgentConfig>): Promise<AgentConfig> => {
    return request<AgentConfig>(`/agents/${id}`, {
      method: 'PUT',
      body: agent,
    });
  },

  /**
   * 删除智能体
   */
  deleteAgent: async (id: string): Promise<void> => {
    return request<void>(`/agents/${id}`, {
      method: 'DELETE',
    });
  },

  /**
   * 根据描述生成 System Prompt
   */
  generatePrompt: async (description: string, name?: string): Promise<{prompt: string}> => {
    return request<{prompt: string}>('/agents/generate-prompt', {
      method: 'POST',
      body: ({ description, name }),
    });
  },

  // --- 形象管理 API ---

  /**
   * 获取形象列表 (支持筛选)
   */
  getAvatars: async (filters: AvatarFilters = {}): Promise<Avatar[]> => {
    const params = new URLSearchParams();
    if (filters.type && filters.type !== 'All') params.append('type', filters.type);
    if (filters.style && filters.style !== 'All') params.append('style', filters.style);
    if (filters.gender && filters.gender !== 'All') params.append('gender', filters.gender);
    if (filters.search) params.append('search', filters.search);
    
    const queryString = params.toString();
    return request<Avatar[]>(`/avatars${queryString ? `?${queryString}` : ''}`);
  },

  /**
   * 创建新形象
   */
  createAvatar: async (avatar: Omit<Avatar, 'id'>): Promise<Avatar> => {
    return request<Avatar>('/avatars', {
      method: 'POST',
      body: avatar,
    });
  },

  /**
   * 更新形象
   */
  updateAvatar: async (id: string, avatar: Partial<Avatar>): Promise<Avatar> => {
    return request<Avatar>(`/avatars/${id}`, {
      method: 'PUT',
      body: avatar,
    });
  },

  /**
   * 删除形象
   */
  deleteAvatar: async (id: string): Promise<void> => {
    return request<void>(`/avatars/${id}`, {
      method: 'DELETE',
    });
  },

  // --- 音色管理 API ---

  /**
   * 获取音色列表 (支持筛选)
   */
  getVoices: async (filters: VoiceFilters = {}): Promise<Voice[]> => {
    const params = new URLSearchParams();
    if (filters.language) params.append('language', filters.language);
    if (filters.gender && filters.gender !== 'All') params.append('gender', filters.gender);
    if (filters.style && filters.style !== 'All') params.append('style', filters.style);
    if (filters.search) params.append('search', filters.search);

    const queryString = params.toString();
    return request<Voice[]>(`/voices${queryString ? `?${queryString}` : ''}`);
  },

  /**
   * 创建新音色 (手动添加)
   */
  createVoice: async (voice: Omit<Voice, 'id'>): Promise<Voice> => {
    return request<Voice>('/voices', {
      method: 'POST',
      body: voice,
    });
  },

  // --- 声音克隆 API ---

  /**
   * 提交声音克隆任务 (上传音频)
   */
  uploadCloneTask: async (file: File, metadata: { name: string, gender: string, language: string }): Promise<VoiceCloneTask> => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('name', metadata.name);
    formData.append('gender', metadata.gender);
    formData.append('language', metadata.language);

    return request<VoiceCloneTask>('/voice-clones', {
        method: 'POST',
        body: formData
    });
  },

  /**
   * 查询克隆任务状态
   */
  getCloneTaskStatus: async (taskId: string): Promise<VoiceCloneTask> => {
    return request<VoiceCloneTask>(`/voice-clones/${taskId}`);
  },

  // --- NanoMate 设备管理 API ---
  getNanoMates: async (): Promise<NanoMateDevice[]> => {
    return request<NanoMateDevice[]>('/nanomates');
  },

  createNanoMate: async (data: { id: string, deviceName: string, pairingPin: string, tags?: string[] }): Promise<NanoMateDevice> => {
    return request<NanoMateDevice>('/nanomates', {
      method: 'POST',
      body: data,
    });
  },

  updateNanoMate: async (id: string, data: { deviceName?: string, tags?: string[], status?: string }): Promise<NanoMateDevice> => {
    return request<NanoMateDevice>(`/nanomates/${id}`, {
      method: 'PUT',
      body: data,
    });
  },

  deleteNanoMate: async (id: string): Promise<void> => {
    return request<void>(`/nanomates/${id}`, {
      method: 'DELETE',
    });
  },

  getNanoMatePackages: async (platform?: string, all: boolean = false, moduleType?: string): Promise<any[]> => {
    let url = '/nanomates/packages';
    const params = new URLSearchParams();
    if (platform) params.append('platform', platform);
    if (all) params.append('all', 'true');
    if (moduleType) params.append('module_type', moduleType);
    if (params.toString()) url += `?${params.toString()}`;
    return request<any[]>(url);
  },

  uploadNanoMatePackage: async (platform: string, version: string, file: File, moduleType: string = 'nanomate'): Promise<any> => {
    const formData = new FormData();
    formData.append('platform', platform);
    formData.append('version', version);
    formData.append('module_type', moduleType);
    formData.append('file', file);
    return request<any>('/nanomates/packages', {
      method: 'POST',
      body: formData,
    });
  },

  /**
   * 上传替换启动脚本 (start_mac.sh / start_win.bat)
   */
  uploadScript: async (platform: string, file: File): Promise<any> => {
    const formData = new FormData();
    formData.append('platform', platform);
    formData.append('version', 'script');
    formData.append('module_type', 'script');
    formData.append('file', file);
    return request<any>('/nanomates/packages', {
      method: 'POST',
      body: formData,
    });
  },

  enableNanoMatePackage: async (packageId: string): Promise<any> => {
    return request<any>(`/nanomates/packages/${packageId}/enable`, {
      method: 'PUT',
    });
  },

  deleteNanoMatePackage: async (packageId: string): Promise<any> => {
    return request<any>(`/nanomates/packages/${packageId}`, {
      method: 'DELETE',
    });
  },

  getPairingStatus: async (deviceId: string): Promise<{status: string, logs: string[]}> => {
    return request<{status: string, logs: string[]}>(`/nanomates/${deviceId}/pairing-status`);
  },

  repairNanoMate: async (id: string, pairingPin: string): Promise<void> => {
    return request<void>(`/nanomates/${id}/pair`, {
      method: 'POST',
      body: JSON.stringify({ pairing_pin: pairingPin }),
    });
  },

  probeNanoMate: async (id: string): Promise<any> => {
    return request<any>(`/nanomates/${id}/probe`, {
      method: 'POST',
    });
  },

  dispatchNanoMateTask: async (id: string, payload: any): Promise<any> => {
    return request<any>(`/nanomates/${id}/dispatch`, {
      method: 'POST',
      body: payload,
    });
  },

  // --- 应用 (Tools) 管理 API ---
  getTools: async (): Promise<Tool[]> => {
    return request<Tool[]>('/apps');
  },

  createTool: async (tool: Omit<Tool, 'id'>): Promise<Tool> => {
    return request<Tool>('/apps', {
      method: 'POST',
      body: tool,
    });
  },

  updateTool: async (id: string, tool: Partial<Tool>): Promise<Tool> => {
    return request<Tool>(`/apps/${id}`, {
      method: 'PUT',
      body: tool,
    });
  },

  deleteTool: async (id: string): Promise<void> => {
    return request<void>(`/apps/${id}`, {
      method: 'DELETE',
    });
  },

  // --- 聊天会话 API ---
  getChatSessions: async (): Promise<any[]> => {
    return request<any[]>('/chats/sessions');
  },

  getAuditSessions: async (userId?: string, limit: number = 50, offset: number = 0): Promise<any[]> => {
    let url = `/chats/sessions?limit=${limit}&offset=${offset}`;
    if (userId) {
      url += `&user_id=${userId}`;
    }
    return request<any[]>(url);
  },

  getRecentAgents: async (): Promise<any[]> => {
    return request<any[]>('/chats/recent-agents');
  },

  createChatSession: async (title?: string): Promise<any> => {
    return request<any>('/chats/sessions', {
      method: 'POST',
      body: ({ title }),
    });
  },

  getChatMessages: async (sessionId: string, limit: number = 50, offset: number = 0): Promise<any[]> => {
    return request<any[]>(`/chats/sessions/${sessionId}/messages?limit=${limit}&offset=${offset}`);
  },

  getInbox: async (status: string = 'needs_attention'): Promise<any[]> => {
    return request<any[]>(`/chats/inbox?status=${status}`);
  },

  resolveSession: async (sessionId: string): Promise<any> => {
    return request<any>(`/chats/inbox/${sessionId}/resolve`, {
      method: 'PUT'
    });
  },

  replySession: async (sessionId: string, content: string): Promise<any> => {
    return request<any>(`/chats/inbox/${sessionId}/reply`, {
      method: 'POST',
      body: ({ content })
    });
  },

  getLatestSession: async (agentId: string): Promise<any> => {
    return request<any>(`/chats/agents/${agentId}/latest-session`);
  },

  getStarredAgents: async (): Promise<AgentConfig[]> => {
    return request<AgentConfig[]>('/agents/starred/me');
  },

  starAgent: async (agentId: string): Promise<void> => {
    return request<void>(`/agents/${agentId}/star`, { method: 'POST' });
  },

  unstarAgent: async (agentId: string): Promise<void> => {
    return request<void>(`/agents/${agentId}/star`, { method: 'DELETE' });
  },

  // --- 认证 API ---
  login: async (username: string, password: string): Promise<{ accessToken: string, tokenType: string }> => {
    // Note: Standard OAuth2 login uses form data
    const formData = new URLSearchParams();
    formData.append('username', username);
    formData.append('password', password);
    
    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      body: formData.toString(),
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.detail || `Login failed: ${response.statusText}`);
    }

    const data = await response.json();
    const camelData = toCamelCase(data);
    localStorage.setItem('agentmate_token', camelData.accessToken);
    return camelData;
  },

  register: async (payload: { email?: string, phone?: string, password: string, fullName?: string }): Promise<any> => {
    const data = await request<any>('/auth/register', {
      method: 'POST',
      body: payload,
    });
    if (data.accessToken) {
      localStorage.setItem('agentmate_token', data.accessToken);
    }
    return data;
  },

  getMe: async (): Promise<any> => {
    return request<any>('/auth/me');
  },

  updateMe: async (payload: { fullName?: string, email?: string, phone?: string }): Promise<any> => {
    return request<any>('/users/me', {
      method: 'PATCH',
      body: payload,
    });
  },

  // --- LLM Provider API ---
  getProviders: async (): Promise<any[]> => {
    return request<any[]>('/providers');
  },
  
  updateProvider: async (providerName: string, data: { apiKey?: string, apiBase?: string, defaultModel?: string }): Promise<any> => {
    return request<any>(`/providers/${providerName}`, {
      method: 'PUT',
      body: data,
    });
  },
  
  activateProvider: async (providerName: string): Promise<any> => {
    return request<any>(`/providers/${providerName}/activate`, {
      method: 'POST',
    });
  },

  // --- 用户管理 API ---
  listUsers: async (): Promise<any[]> => {
    return request<any[]>('/users');
  },

  changePassword: async (oldPassword: string, newPassword: string): Promise<any> => {
    return request<any>('/users/change-password', {
      method: 'POST',
      body: ({ oldPassword: oldPassword, newPassword: newPassword }),
    });
  },

  activateUser: async (userId: string): Promise<any> => {
    return request<any>(`/users/${userId}/activate`, {
      method: 'POST',
    });
  },

  deactivateUser: async (userId: string): Promise<any> => {
    return request<any>(`/users/${userId}/deactivate`, {
      method: 'POST',
    });
  },

  resetUserPassword: async (userId: string, newPassword: string): Promise<any> => {
    return request<any>(`/users/${userId}/reset-password`, {
      method: 'POST',
      body: ({ newPassword: newPassword }),
    });
  },

  logout: () => {
    localStorage.removeItem('agentmate_token');
    window.location.hash = '/login';
  }
};

