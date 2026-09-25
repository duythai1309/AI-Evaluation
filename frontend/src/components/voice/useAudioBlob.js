import { useEffect, useState } from 'react';
import { voiceApi } from './voiceApi.js';

export function useAudioBlob(clipId) {
  const [state, setState] = useState({ url: null, loading: false, error: null });

  useEffect(() => {
    if (!clipId) {
      setState({ url: null, loading: false, error: null });
      return undefined;
    }
    let alive = true;
    let objectUrl = null;
    setState({ url: null, loading: true, error: null });
    voiceApi.voiceClipAudio(clipId)
      .then((blob) => {
        if (!alive) return;
        objectUrl = URL.createObjectURL(blob);
        setState({ url: objectUrl, loading: false, error: null });
      })
      .catch((error) => alive && setState({ url: null, loading: false, error }));
    return () => {
      alive = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [clipId]);

  return state;
}
