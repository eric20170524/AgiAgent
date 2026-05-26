
import { Avatar, Voice, AgentConfig, AppProject } from './types';

export const AVATARS: Avatar[] = [];

export const VOICES: Voice[] = [];

export const DEFAULT_AGENT: AgentConfig = {
  id: 'new_agent',
  name: 'My New Agent',
  description: 'A helpful digital assistant.',
  avatarId: '', 
  voiceId: '',
  systemInstruction: 'You are a helpful, friendly, and professional AI digital human assistant. Keep your answers concise and engaging.',
  greeting: 'Hi there! How can I help you today?',
  suggestedQuestions: ['Who are you?', 'What can you do?', 'Tell me a joke.'],
  linkedNanomateIds: []
};

export const FEATURED_TEMPLATES = [
  { title: "Customer Support", desc: "Professional photo-realistic agent for inquiries.", color: "bg-blue-100 text-blue-600" },
  { title: "Virtual Idol", desc: "Interactive Live2D character for entertainment.", color: "bg-pink-100 text-pink-600" },
  { title: "Legal Consultant", desc: "Knowledgeable photo agent for professional advice.", color: "bg-slate-100 text-slate-600" },
  { title: "Anime Tutor", desc: "Fun Live2D companion for language learning.", color: "bg-purple-100 text-purple-600" },
];

export const AVATAR_FILTERS = {
    gender: ['filterGender', 'male', 'female'],
    ethnicity: ['filterEthnicity', 'Asian', 'Caucasian'],
    color: ['filterColorScheme', 'Warm', 'Cool'],
    age: ['filterAge', 'Youth', 'Middle-aged'],
    style: ['filterStyle', 'Realistic', 'Anime'],
    clothing: ['filterClothing', 'Business', 'Casual']
};

export const VOICE_FILTERS = {
    language: ['filterLanguage', 'langZh', 'langEn'],
    scenario: ['filterScenario', 'Customer Service', 'News', 'Chat'],
    style: ['filterStyleChar', 'styleSweet', 'stylePeaceful', 'stylePassionate', 'styleFormal']
};
