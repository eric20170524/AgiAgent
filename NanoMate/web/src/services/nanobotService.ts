/**
 * NanoMate API Client
 *
 * 与后端 NanoMate API 通信
 */

// @ts-ignore
const API_BASE_URL = typeof __API_BASE_URL__ !== 'undefined' ? __API_BASE_URL__ : '/api';

// ============== 错误类型 ==============

export class ApiError extends Error {
  constructor(
    message: string,
    public statusCode: number = 500,
    public code?: string
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export class NetworkError extends Error {
  constructor(message: string = 'Network error - please check if backend is running') {
    super(message);
    this.name = 'NetworkError';
  }
}

export class TimeoutError extends Error {
  constructor(message: string = 'Request timeout') {
    super(message);
    this.name = 'TimeoutError';
  }
}

// ============== 类型定义 ==============

export interface NanobotStatus {
  configured: boolean;
  model?: string;
  providers?: Record<string, boolean>;
  error?: string;
  message?: string;
}

export interface GatewayStatus {
  running: boolean;
  pid?: number;
}

export interface GatewayStartRequest {
  port?: number;
  verbose?: boolean;
}

export interface ChannelStatus {
  [channelId: string]: {
    enabled: boolean;
    config: string;
    connected?: boolean;
    user_id?: string;
    pairing_pin?: string;
    device_id?: string;
  };
}

export interface CronJob {
  id: string;
  name: string;
  schedule: string;
  status: string;
  next_run: string;
}

export interface CronAddRequest {
  name: string;
  message: string;
  every?: number;
  cron_expr?: string;
  tz?: string;
  deliver?: boolean;
  to?: string;
  channel?: string;
}

export interface ProviderLoginRequest {
  provider: string;
}

export interface EngineeringSubmitRequest {
  message: string;
  thread_id?: string;
  source?: string;
  project_id?: string;
  project_path?: string;
  agentos_port?: number;
  agentos_api_url?: string;
}

export interface EngineeringProgress {
  total: number;
  success: number;
  failed: number;
  running: number;
  pending: number;
  suspended: number;
  cancelled: number;
}

export interface EngineeringTaskStatus {
  thread_id?: string;
  dag_id?: string;
  project_id?: string;
  phase: string;
  summary: string;
  progress: EngineeringProgress;
  current_nodes: Array<Record<string, any>>;
  hitl_pending: Array<Record<string, any>>;
  worker_heartbeats: Array<Record<string, any>>;
  artifacts: Array<Record<string, any>>;
  errors: Array<Record<string, any>>;
}

export interface EngineeringSubmitResponse {
  status: 'submitted' | 'needs_project';
  thread_id: string;
  message?: string;
  required_fields?: string[];
  dag_id?: string;
  project?: Record<string, any>;
  agentos?: Record<string, any>;
  task_status?: EngineeringTaskStatus;
}

// ============== Channel Types ==============

export interface ChannelConfig {
  enabled: boolean;
  // WhatsApp
  bridge_url?: string;
  bridge_token?: string;
  allow_from?: string[];
  // Telegram
  token?: string;
  proxy?: string;
  reply_to_message?: boolean;
  // Discord
  gateway_url?: string;
  intents?: number;
  // Feishu
  app_id?: string;
  app_secret?: string;
  encrypt_key?: string;
  verification_token?: string;
  react_emoji?: string;
  // Mochat
  base_url?: string;
  socket_url?: string;
  claw_token?: string;
  agent_user_id?: string;
  sessions?: string[];
  panels?: string[];
  // DingTalk
  client_id?: string;
  client_secret?: string;
  // Email
  imap_host?: string;
  imap_port?: number;
  imap_username?: string;
  imap_password?: string;
  smtp_host?: string;
  smtp_port?: number;
  smtp_username?: string;
  smtp_password?: string;
  from_address?: string;
  // Slack
  app_token?: string;
  bot_token?: string;
  // QQ
  uin?: string;
  password?: string;
  secret?: string;
  // AgentMate
  broker?: string;
  port?: number;
  username?: string;
  use_tls?: boolean;
  device_id?: string;
  pairing_info?: {
    device_id: string;
    pairing_pin: string;
    public_key: string;
  };
}

export interface ChannelToggleRequest {
  enabled: boolean;
}

// ============== Provider Types ==============

export interface ProviderConfig {
  api_key?: string;
  api_base?: string;
  model?: string;
  extra_headers?: Record<string, string>;
}

export interface ProviderUpdateRequest {
  api_key?: string;
  api_base?: string;
  model?: string;
  extra_headers?: Record<string, string>;
}

// ============== 辅助函数 ==============

async function request<T>(
  endpoint: string,
  options: RequestInit = {},
  mockData?: T
): Promise<T> {
  try {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
      ...options,
    });

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new ApiError(
        errorData.detail || `API Error: ${response.statusText}`,
        response.status,
        errorData.code
      );
    }

    return await response.json();
  } catch (error) {
    // 如果有 mock data 则返回 mock
    if (mockData !== undefined) {
      console.warn(`Backend unavailable, using mock data for ${endpoint}`);
      return mockData;
    }
    // 抛出错误
    throw error;
  }
}

// ============== NanoMate API ==============


// 驼峰命名转下划线命名 (仅浅层转换)
function toSnakeCase(obj: any): any {
  if (Array.isArray(obj)) {
    return obj; // 假设配置中的数组没有对象需要转换
  } else if (obj !== null && typeof obj === 'object') {
    return Object.keys(obj).reduce((result, key) => {
      const snakeKey = key.replace(/([A-Z])/g, "_$1").toLowerCase();
      result[snakeKey] = obj[key];
      return result;
    }, {} as any);
  }
  return obj;
}

export const nanobotApi = {
  // ========== 基础功能 ==========

  /**
   * 获取 NanoMate 状态
   */
  getStatus: async (): Promise<NanobotStatus> => {
    const mockStatus: NanobotStatus = {
      configured: true,
      model: 'anthropic/claude-opus-4-5',
      providers: {
        openrouter: true,
        anthropic: false,
        openai: false,
      }
    };
    return request<NanobotStatus>('/v1/nanobot/status', {}, mockStatus);
  },

  /**
   * 初始化配置
   */
  onboard: async (): Promise<{ success: boolean; message?: string; error?: string }> => {
    const mockResponse = { success: true, message: 'Config initialized' };
    return request<{ success: boolean; message?: string; error?: string }>(
      '/v1/nanobot/onboard',
      { method: 'POST' },
      mockResponse
    );
  },

  // ========== Agent-OS 工程任务 ==========

  submitEngineeringTask: async (
    payload: EngineeringSubmitRequest
  ): Promise<EngineeringSubmitResponse> => {
    return request<EngineeringSubmitResponse>(
      '/v1/nanomate/engineering/submit',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  },

  getEngineeringStatus: async (
    dagId: string,
    params: {
      thread_id?: string;
      agentos_port?: number;
      agentos_api_url?: string;
    } = {}
  ): Promise<EngineeringTaskStatus> => {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null) {
        search.set(key, String(value));
      }
    });
    const suffix = search.toString() ? `?${search.toString()}` : '';
    return request<EngineeringTaskStatus>(`/v1/nanomate/engineering/status/${dagId}${suffix}`);
  },

  getEngineeringThread: async (threadId: string): Promise<Record<string, any>> => {
    return request<Record<string, any>>(`/v1/nanomate/engineering/thread/${encodeURIComponent(threadId)}`);
  },

  respondEngineeringHitl: async (payload: {
    task_id: string;
    decision: string;
    thread_id?: string;
    agentos_port?: number;
    agentos_api_url?: string;
  }): Promise<{ status: string }> => {
    return request<{ status: string }>(
      '/v1/nanomate/engineering/hitl/respond',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  },


  // ========== Agent 控制 ==========

  /**
   * 获取 Agent 配置
   */
  getAgentConfig: async (): Promise<{
    provider: string;
    model: string;
    max_tokens: number;
    temperature: number;
  }> => {
    const mockConfig = {
      provider: 'auto',
      model: 'anthropic/claude-opus-4-5',
      max_tokens: 8192,
      temperature: 0.1,
    };
    return request<{
      provider: string;
      model: string;
      max_tokens: number;
      temperature: number;
    }>('/v1/nanobot/agent/config', {}, mockConfig);
  },

  /**
   * 更新 Agent 配置
   */
  updateAgentConfig: async (config: {
    provider?: string;
    model?: string;
    max_tokens?: number;
    temperature?: number;
  }): Promise<{ success: boolean; message?: string; error?: string }> => {
    return request<{ success: boolean; message?: string; error?: string }>(
      '/v1/nanobot/agent/config',
      {
        method: 'PUT',
        body: JSON.stringify(config),
      }
    );
  },

  // ========== Gateway 控制 ==========

  /**
   * 获取网关状态
   */
  getGatewayStatus: async (): Promise<GatewayStatus> => {
    const mockStatus: GatewayStatus = { running: false };
    return request<GatewayStatus>('/v1/nanobot/gateway/status', {}, mockStatus);
  },

  /**
   * 启动网关
   */
  startGateway: async (port: number = 18790, verbose: boolean = false): Promise<{ success: boolean; message?: string; error?: string }> => {
    const mockResponse = { success: true, message: 'Gateway started' };
    return request<{ success: boolean; message?: string; error?: string }>(
      '/v1/nanobot/gateway/start',
      {
        method: 'POST',
        body: JSON.stringify({ port, verbose }),
      },
      mockResponse
    );
  },

  /**
   * 停止网关
   */
  stopGateway: async (): Promise<{ success: boolean; message?: string; error?: string }> => {
    const mockResponse = { success: true, message: 'Gateway stopped' };
    return request<{ success: boolean; message?: string; error?: string }>(
      '/v1/nanobot/gateway/stop',
      { method: 'POST' },
      mockResponse
    );
  },

  // ========== Channels ==========

  /**
   * 获取通道状态
   */
  getChannelsStatus: async (): Promise<ChannelStatus> => {
    return request<ChannelStatus>('/v1/nanobot/channels/status', {});
  },

  /**
   * 获取通道配置
   */
  getChannelConfig: async (channelName: string): Promise<ChannelConfig> => {
    const res = await request<any>(`/v1/nanobot/channels/${channelName}`, {});
    return toSnakeCase(res);
  },

  /**
   * 更新通道配置
   */
  updateChannelConfig: async (
    channelName: string,
    config: Partial<ChannelConfig>
  ): Promise<{ success: boolean; message?: string; error?: string }> => {
    return request<{ success: boolean; message?: string; error?: string }>(
      `/v1/nanobot/channels/${channelName}`,
      {
        method: 'PUT',
        body: JSON.stringify(config),
      }
    );
  },

  /**
   * 启用/禁用通道
   */
  toggleChannel: async (
    channelName: string,
    enabled: boolean
  ): Promise<{ success: boolean; message?: string; error?: string }> => {
    return request<{ success: boolean; message?: string; error?: string }>(
      `/v1/nanobot/channels/${channelName}/toggle`,
      {
        method: 'POST',
        body: JSON.stringify({ enabled }),
      }
    );
  },

  // ========== Cron 定时任务 ==========

  /**
   * 获取定时任务列表
   */
  getCronJobs: async (includeDisabled: boolean = false): Promise<{ jobs: CronJob[] }> => {
    const mockJobs: { jobs: CronJob[] } = { jobs: [] };
    return request<{ jobs: CronJob[] }>(
      `/v1/nanobot/cron/list?all=${includeDisabled}`,
      {},
      mockJobs
    );
  },

  /**
   * 添加定时任务
   */
  addCronJob: async (job: CronAddRequest): Promise<{ success: boolean; message?: string; error?: string }> => {
    const mockResponse = { success: true, message: 'Job added' };
    return request<{ success: boolean; message?: string; error?: string }>(
      '/v1/nanobot/cron/add',
      {
        method: 'POST',
        body: JSON.stringify(job),
      },
      mockResponse
    );
  },

  /**
   * 删除定时任务
   */
  removeCronJob: async (jobId: string): Promise<{ success: boolean; message?: string; error?: string }> => {
    const mockResponse = { success: true, message: 'Job removed' };
    return request<{ success: boolean; message?: string; error?: string }>(
      `/v1/nanobot/cron/${jobId}`,
      { method: 'DELETE' },
      mockResponse
    );
  },

  /**
   * 切换定时任务状态
   */
  toggleCronJob: async (jobId: string, disable: boolean = false): Promise<{ success: boolean; message?: string; error?: string }> => {
    const mockResponse = { success: true, message: disable ? 'Job disabled' : 'Job enabled' };
    return request<{ success: boolean; message?: string; error?: string }>(
      `/v1/nanobot/cron/${jobId}/toggle`,
      {
        method: 'POST',
        body: JSON.stringify({ disable }),
      },
      mockResponse
    );
  },

  /**
   * 手动执行定时任务
   */
  runCronJob: async (jobId: string, force: boolean = false): Promise<{ success: boolean; response?: string; error?: string }> => {
    const mockResponse = { success: true, response: 'Job executed' };
    return request<{ success: boolean; response?: string; error?: string }>(
      `/v1/nanobot/cron/${jobId}/run?force=${force}`,
      { method: 'POST' },
      mockResponse
    );
  },

  // ========== Provider 登录 ==========

  /**
   * OAuth 登录
   */
  providerLogin: async (provider: string): Promise<{ success: boolean; message?: string; error?: string }> => {
    return request<{ success: boolean; message?: string; error?: string }>(
      '/v1/nanobot/providers/login',
      {
        method: 'POST',
        body: JSON.stringify({ provider }),
      }
    );
  },

  // ========== Providers ==========

  /**
   * 获取供应商配置
   */
  getProviderConfig: async (providerName: string): Promise<ProviderConfig> => {
    const res = await request<any>(`/v1/nanobot/providers/${providerName}`, {});
    return toSnakeCase(res);
  },

  /**
   * 更新供应商配置
   */
  updateProviderConfig: async (
    providerName: string,
    config: ProviderUpdateRequest
  ): Promise<{ success: boolean; message?: string; error?: string }> => {
    return request<{ success: boolean; message?: string; error?: string }>(
      `/v1/nanobot/providers/${providerName}`,
      {
        method: 'PUT',
        body: JSON.stringify(config),
      }
    );
  },

  /**
   * 清除供应商配置
   */
  clearProviderConfig: async (providerName: string): Promise<{ success: boolean; message?: string; error?: string }> => {
    return request<{ success: boolean; message?: string; error?: string }>(
      `/v1/nanobot/providers/${providerName}`,
      {
        method: 'DELETE',
      }
    );
  },

  /**
   * 测试供应商连接
   */
  testProviderConnection: async (
    providerName: string,
    config?: ProviderUpdateRequest
  ): Promise<{ success: boolean; message?: string; error?: string }> => {
    return request<{ success: boolean; message?: string; error?: string }>(
      `/v1/nanobot/providers/${providerName}/test`,
      {
        method: 'POST',
        ...(config ? { body: JSON.stringify(config) } : {}),
      }
    );
  },

  // ========== Logs 管理 ==========

  /**
   * 获取可用日志文件列表
   */
  getLogFiles: async (): Promise<{ files: Array<{ name: string, path: string, size: number, modified: number }> }> => {
    return request('/v1/nanobot/logs/files', {}, { files: [] });
  },

  // ========== Diagnostics 管理 ==========
  
  /**
   * 诊断 AgentMate 云端连通性
   */
  probeAgentMate: async (): Promise<any> => {
    return request<any>('/v1/nanobot/diagnostics/agentmate', {
      method: 'GET',
    });
  },
};


// Workspace
export const getWorkspaceTree = async () => {
  const response = await fetch(`${API_BASE_URL}/v1/nanobot/workspace/tree`);
  if (!response.ok) {
    const err = await response.json();
    throw new Error(err.detail || 'Failed to fetch workspace tree');
  }
  return response.json();
};

// Sessions
export const getSessions = async () => {
  const response = await fetch(`${API_BASE_URL}/v1/nanobot/sessions/`);
  if (!response.ok) {
    const err = await response.json();
    throw new Error(err.detail || 'Failed to fetch sessions');
  }
  return response.json();
};

export const getWorkspaceFile = async (path: string) => {
  const response = await fetch(`${API_BASE_URL}/v1/nanobot/workspace/file?path=${encodeURIComponent(path)}`);
  if (!response.ok) {
    const err = await response.json();
    throw new Error(err.detail || 'Failed to fetch file content');
  }
  return response.json();
};

// ============== License API ==============

export interface LicenseStatus {
  activated: boolean;
  machine_code: string;
  license_code?: string;
}

export const licenseApi = {
  getStatus: (): Promise<LicenseStatus> => {
    return request<LicenseStatus>('/v1/license/status');
  },
  activate: (licenseCode: string): Promise<{ ok: boolean; message: string }> => {
    return request<{ ok: boolean; message: string }>('/v1/license/activate', {
      method: 'POST',
      body: JSON.stringify({ license_code: licenseCode }),
    });
  },
  deactivate: (): Promise<{ success: boolean }> => {
    return request<{ success: boolean }>('/v1/license/deactivate', {
      method: 'POST',
    });
  },
};

