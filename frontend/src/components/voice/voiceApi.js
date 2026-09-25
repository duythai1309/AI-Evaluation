import { api } from '../../utils/api.js';
import { mockVoiceApi } from './mockVoiceApi.js';

// Mọi màn Voice Eval đi qua facade này; không rải điều kiện mock khắp UI.
export const voiceApi = import.meta.env.VITE_VOICE_MOCK === '1' ? mockVoiceApi : api;
