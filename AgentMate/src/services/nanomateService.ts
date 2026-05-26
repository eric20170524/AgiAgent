import { api } from './api';

export interface NanoMateDevice {
  id: string;
  userId: string;
  deviceName: string;
  status: 'online' | 'offline' | 'busy';
  lastHeartbeat?: string;
  createdAt: string;
  updatedAt: string;
}

export const nanomateService = {
  getNanoMates: async (): Promise<NanoMateDevice[]> => {
    return await api.getNanoMates();
  },

  createNanoMate: async (id: string, deviceName: string, pairingPin: string): Promise<NanoMateDevice> => {
    return await api.createNanoMate({ id, deviceName, pairingPin });
  },

  updateNanoMate: async (id: string, data: Partial<NanoMateDevice>): Promise<NanoMateDevice> => {
    return await api.updateNanoMate(id, data);
  },

  deleteNanoMate: async (id: string): Promise<void> => {
    await api.deleteNanoMate(id);
  }
};
