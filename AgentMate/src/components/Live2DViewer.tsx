
import React, { useEffect, useRef, useState, forwardRef, useImperativeHandle } from 'react';
import { Loader2, AlertCircle } from 'lucide-react';

// Global declaration for PIXI and Live2D
declare global {
  interface Window {
    PIXI: any;
    Live2DCubismCore: any;
    Live2D: any; // Cubism 2 Core global
  }
}

export interface Live2DViewerRef {
  motion: (group: string, index?: number) => void;
  speak: (text: string, language?: 'en' | 'zh') => void;
  expression: (name: string) => void;
  playAudio: (base64Audio: string) => Promise<void>;
  resumeAudio: () => Promise<void>;
}

interface Live2DViewerProps {
  modelUrl: string;
  className?: string;
  autoInteract?: boolean; // 是否开启鼠标跟随交互
}

// Define libs using the exact URLs from the working 'guansss/live2d-viewer-web' demo
const LIBS = {
  cubism2: "https://cdn.jsdelivr.net/gh/dylanNew/live2d/webgl/Live2D/lib/live2d.min.js",
  cubism4: "https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js",
  pixi: "https://cdn.jsdelivr.net/npm/pixi.js@6.5.2/dist/browser/pixi.min.js",
  plugin: "https://cdn.jsdelivr.net/npm/pixi-live2d-display/dist/index.min.js"
};

// Singleton promise to prevent race conditions
let loaderPromise: Promise<void> | null = null;

const loadScript = (src: string): Promise<void> => {
  return new Promise((resolve, reject) => {
    if (document.querySelector(`script[src="${src}"]`)) {
      resolve();
      return;
    }
    const script = document.createElement('script');
    script.src = src;
    script.crossOrigin = "anonymous";
    script.onload = () => resolve();
    script.onerror = () => reject(new Error(`Failed to load script: ${src}`));
    document.head.appendChild(script);
  });
};

const initGlobalLibs = async () => {
  if (window.PIXI && window.PIXI.live2d && window.Live2D && window.Live2DCubismCore) return;
  
  if (!loaderPromise) {
    loaderPromise = (async () => {
      console.log("[Live2D] Starting strict dependency loading...");
      if (!window.Live2D) await loadScript(LIBS.cubism2);
      if (!window.Live2DCubismCore) await loadScript(LIBS.cubism4);
      if (!window.PIXI) await loadScript(LIBS.pixi);
      if (!window.PIXI) throw new Error("PixiJS failed to initialize window.PIXI");
      if (!window.PIXI.live2d) await loadScript(LIBS.plugin);

      let attempts = 0;
      while ((!window.PIXI.live2d || !window.Live2D) && attempts < 10) {
          await new Promise(r => setTimeout(r, 100));
          attempts++;
      }
      
      if (window.PIXI.Ticker && window.PIXI.Ticker.shared) {
         if (!window.PIXI.Ticker.shared.started) window.PIXI.Ticker.shared.start();
      }
      console.log("[Live2D] Engine Ready.");
    })();
  }
  return loaderPromise;
};

const Live2DViewer = forwardRef<Live2DViewerRef, Live2DViewerProps>(({ modelUrl, className, autoInteract = true }, ref) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [errorMsg, setErrorMsg] = useState('');
  
  const appRef = useRef<any>(null);
  const modelRef = useRef<any>(null);
  
  const audioContextRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const audioSourceRef = useRef<AudioBufferSourceNode | null>(null);
  const currentAudioIdRef = useRef<number>(0);
  
  // Stores the reference to the current lip-sync ticker function
  const lipSyncCallbackRef = useRef<(() => void) | null>(null);

  // Helper to set mouth open parameter for both Cubism 2 and 4
  const setMouthOpen = (model: any, value: number) => {
    const core = model.internalModel?.coreModel;
    if (!core) return;

    // Cubism 4 (Parameter IDs usually start with Param...)
    if (core.setParameterValueById) {
        core.setParameterValueById('ParamMouthOpen', value);
    } 
    // Cubism 2 (Parameter IDs usually UPPERCASE)
    else if (core.setParamFloat) {
        core.setParamFloat('PARAM_MOUTH_OPEN', value);
    }
  };

  // Expose methods
  useImperativeHandle(ref, () => ({
    resumeAudio: async () => {
        if (!audioContextRef.current) {
            audioContextRef.current = new (window.AudioContext || (window as any).webkitAudioContext)();
        }
        if (audioContextRef.current.state === 'suspended') {
            await audioContextRef.current.resume();
            console.log("[Live2D] AudioContext resumed");
        }
    },
    expression: (name: string) => {
        if (modelRef.current) {
            try {
                console.log(`[Live2D] Triggering expression: ${name}`);
                modelRef.current.expression(name);
            } catch (e) {
                console.warn(`[Live2D] Expression ${name} failed`, e);
            }
        }
    },
    playAudio: async (base64Audio: string) => {
        const audioId = ++currentAudioIdRef.current;
        
        if (!modelRef.current || !appRef.current) return;

        // Cleanup previous audio immediately
        if (audioSourceRef.current) {
            try { audioSourceRef.current.stop(); } catch(e) {}
            audioSourceRef.current = null;
        }
        if (lipSyncCallbackRef.current) {
            appRef.current.ticker.remove(lipSyncCallbackRef.current);
            lipSyncCallbackRef.current = null;
            setMouthOpen(modelRef.current, 0);
        }

        try {
            if (!audioContextRef.current) {
                audioContextRef.current = new (window.AudioContext || (window as any).webkitAudioContext)();
            }
            const ctx = audioContextRef.current;
            if (ctx.state === 'suspended') {
                await ctx.resume();
            }

            const audioData = Uint8Array.from(atob(base64Audio), c => c.charCodeAt(0));
            const buffer = await ctx.decodeAudioData(audioData.buffer);

            // Check if a new request has started while we were decoding
            if (audioId !== currentAudioIdRef.current) {
                console.log("[Live2D] Audio playback cancelled due to new request");
                return;
            }

            const source = ctx.createBufferSource();
            source.buffer = buffer;

            const analyser = ctx.createAnalyser();
            analyser.fftSize = 256;
            source.connect(analyser);
            analyser.connect(ctx.destination);

            audioSourceRef.current = source;
            analyserRef.current = analyser;

            source.start(0);
            // ... rest of the code

            const dataArray = new Uint8Array(analyser.frequencyBinCount);
            const lipSyncLoop = () => {
                if (!modelRef.current || !analyserRef.current) return;
                analyserRef.current.getByteFrequencyData(dataArray);
                
                // Calculate volume
                let sum = 0;
                for (let i = 0; i < dataArray.length; i++) {
                    sum += dataArray[i];
                }
                const average = sum / dataArray.length;
                const volume = Math.min(1.0, average / 50); // Normalize

                setMouthOpen(modelRef.current, volume);
            };

            lipSyncCallbackRef.current = lipSyncLoop;
            appRef.current.ticker.add(lipSyncLoop);

            source.onended = () => {
                if (lipSyncCallbackRef.current) {
                    appRef.current?.ticker.remove(lipSyncCallbackRef.current);
                    lipSyncCallbackRef.current = null;
                }
                if (modelRef.current) {
                    setMouthOpen(modelRef.current, 0);
                }
            };

        } catch (e) {
            console.error("[Live2D] Audio Playback Error:", e);
        }
    },
    motion: (group: string) => {
      if (modelRef.current) {
        try {
           console.log(`[Live2D] Triggering motion: ${group}`);
           modelRef.current.motion(group, undefined, 3);
        } catch(e) {
           try { modelRef.current.tap(0,0); } catch(e2) {}
        }
      }
    },
    speak: (text: string, language: 'en' | 'zh' = 'zh') => {
       if (!modelRef.current || !appRef.current) return;
       
       // 1. Cancel previous speech and cleanup ticker
       window.speechSynthesis.cancel();
       if (lipSyncCallbackRef.current) {
           appRef.current.ticker.remove(lipSyncCallbackRef.current);
           lipSyncCallbackRef.current = null;
           setMouthOpen(modelRef.current, 0);
       }

       // 2. Chunking Strategy:
       // Split long text into sentences to avoid browser TTS time limits (e.g. Chrome stops after ~15s)
       // Match sentence delimiters (. ! ? 。 ！ ？) or newline, keeping the delimiter attached
       const rawChunks = text.match(/[^.!?。！？\n]+[.!?。！？\n]*|.+/g) || [text];
       const chunks = rawChunks.map(s => s.trim()).filter(s => s.length > 0);
       
       let currentChunkIndex = 0;

       // 3. Voice Setup
       const voices = window.speechSynthesis.getVoices();
       const langCode = language === 'zh' ? 'zh-CN' : 'en-US';
       
       // Try to pick a female voice or Google voice for better quality
       const preferredVoice = voices.find(v => 
         v.lang.includes(language === 'zh' ? 'zh' : 'en') && 
         (v.name.includes('Female') || v.name.includes('Google') || v.name.includes('Xiaoxiao') || v.name.includes('Samantha'))
       );

       // 4. Lip Sync Logic
       const lipSyncLoop = () => {
           if (!modelRef.current) return;
           // Use sine wave + cosine for more organic mouth movement
           const now = Date.now() / 100;
           const value = (Math.sin(now) + Math.cos(now * 0.8)) * 0.4 + 0.5;
           // Add jitter
           const jitter = Math.random() * 0.2;
           setMouthOpen(modelRef.current, Math.min(1.0, Math.max(0.0, value + jitter)));
       };

       const startLipSync = () => {
           if (!lipSyncCallbackRef.current) {
               lipSyncCallbackRef.current = lipSyncLoop;
               appRef.current.ticker.add(lipSyncLoop);
           }
       };

       const stopLipSync = () => {
           if (lipSyncCallbackRef.current) {
               appRef.current?.ticker.remove(lipSyncCallbackRef.current);
               lipSyncCallbackRef.current = null;
           }
           if (modelRef.current) {
               setMouthOpen(modelRef.current, 0);
           }
       };

       // 5. Recursive Playback Function
       // Plays chunks sequentially. This ensures long text is fully read.
       const playNextChunk = () => {
           if (currentChunkIndex >= chunks.length) {
               console.log("[Live2D] Full speech finished.");
               stopLipSync();
               return;
           }

           const chunkText = chunks[currentChunkIndex];
           const utterance = new SpeechSynthesisUtterance(chunkText);
           utterance.lang = langCode;
           if (preferredVoice) utterance.voice = preferredVoice;
           utterance.rate = 1.0;
           utterance.pitch = 1.1; 

           utterance.onstart = () => {
               console.log(`[Live2D] Speaking chunk ${currentChunkIndex + 1}/${chunks.length}`);
               startLipSync();
               
               // Trigger random motion occasionally
               if (Math.random() > 0.7) {
                   const motions = ['Tap', 'TapBody', 'Flick', 'Shake'];
                   const randomMotion = motions[Math.floor(Math.random() * motions.length)];
                   try { modelRef.current.motion(randomMotion); } catch(e) {}
               }
           };

           utterance.onend = () => {
               // Move to next chunk
               currentChunkIndex++;
               playNextChunk();
           };

           utterance.onerror = (e) => {
               console.error("[Live2D] TTS Chunk Error:", e);
               // Try to skip to next chunk if one fails
               currentChunkIndex++;
               playNextChunk();
           };

           // Store in window to prevent Garbage Collection during playback
           (window as any)._currentUtterance = utterance;
           window.speechSynthesis.speak(utterance);
       };

       // Start playback
       playNextChunk();
    }
  }));

  useEffect(() => {
    let isMounted = true;
    let resizeObserver: ResizeObserver | null = null;

    const loadModel = async () => {
      setStatus('loading');
      setErrorMsg('');

      try {
        await initGlobalLibs();
        await new Promise(r => setTimeout(r, 50));

        if (!isMounted) return;
        if (!canvasRef.current || !containerRef.current) return;

        if (appRef.current) {
          try { appRef.current.destroy(false, { children: true }); } catch(e) {}
          appRef.current = null;
        }

        const app = new window.PIXI.Application({
          view: canvasRef.current,
          autoStart: true,
          backgroundAlpha: 0,
          resizeTo: containerRef.current,
          resolution: window.devicePixelRatio || 1,
          autoDensity: true,
        });
        appRef.current = app;

        const Live2DModel = window.PIXI.live2d.Live2DModel;
        console.log(`[Live2D] Loading Model: ${modelUrl}`);
        
        const model = await Live2DModel.from(modelUrl, {
           autoInteract: autoInteract, 
           onError: (e: any) => console.warn("[Live2D] Model warning:", e)
        });

        if (!isMounted) {
          model.destroy();
          app.destroy();
          return;
        }

        modelRef.current = model;
        app.stage.addChild(model);

        const fit = () => {
           if (!containerRef.current || !app.renderer || !model) return;
           
           const w = containerRef.current.clientWidth;
           const h = containerRef.current.clientHeight;
           if (w === 0 || h === 0) return;

           model.scale.set(1, 1);
           const modelW = model.width;
           const modelH = model.height;
           const scaleY = (h * 0.8) / modelH;
           const scaleX = (w * 0.9) / modelW;
           let scale = Math.min(scaleX, scaleY);
           if (scale === 0 || !isFinite(scale)) scale = 0.2;
           
           model.scale.set(scale);
           model.anchor.set(0.5, 0.5);
           model.x = w / 2;
           model.y = h * 0.55; 
        };
        
        fit();

        model.on('hit', (hitAreas: string[]) => {
            if (!autoInteract) return;
            if (hitAreas.includes('Body') || hitAreas.includes('body')) {
                model.motion('TapBody');
            } else if (hitAreas.includes('Head') || hitAreas.includes('head')) {
                model.motion('Tap');
            }
        });
        
        resizeObserver = new ResizeObserver(() => {
             if (appRef.current) appRef.current.resize();
             fit();
        });
        resizeObserver.observe(containerRef.current);

        setStatus('ready');

      } catch (err: any) {
        console.error("[Live2D] Fatal Error:", err);
        if (isMounted) {
            setStatus('error');
            setErrorMsg(err.message || "Failed to load Live2D model");
        }
      }
    };

    loadModel();

    return () => {
      isMounted = false;
      window.speechSynthesis.cancel(); // Stop speech on unmount
      
      // Cleanup ticker listener
      if (lipSyncCallbackRef.current && appRef.current) {
          appRef.current.ticker.remove(lipSyncCallbackRef.current);
      }
      
      if (resizeObserver) resizeObserver.disconnect();
      if (appRef.current) {
         try { appRef.current.destroy(false, { children: true }); } catch(e) {}
      }
    };
  }, [modelUrl, autoInteract]);

  return (
    <div ref={containerRef} className={`relative w-full h-full ${className || ''}`}>
      {status === 'loading' && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-slate-50/50 backdrop-blur-sm z-10 rounded-xl">
           <Loader2 className="animate-spin text-indigo-600 mb-2" size={32} />
        </div>
      )}
      {status === 'error' && (
         <div className="absolute inset-0 flex flex-col items-center justify-center bg-slate-50 p-4 z-20 text-center rounded-xl">
            <AlertCircle className="text-red-500 mb-2" size={32} />
            <h3 className="text-sm font-bold text-slate-800">Load Failed</h3>
            <p className="text-xs text-slate-500 mt-1 max-w-[200px] truncate">{errorMsg}</p>
         </div>
      )}
      <canvas ref={canvasRef} className="block w-full h-full" />
    </div>
  );
});

Live2DViewer.displayName = 'Live2DViewer';

export default Live2DViewer;
