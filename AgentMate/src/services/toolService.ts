import { api } from './api';
import { Tool } from '../types';

/**
 * @deprecated Use api from ./api instead.
 */
export const toolService = {
  getTools: api.getTools,
  createTool: api.createTool,
  updateTool: api.updateTool,
  deleteTool: api.deleteTool,
};

export type { Tool };
