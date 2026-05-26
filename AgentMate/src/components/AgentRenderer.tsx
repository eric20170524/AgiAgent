import React, { useEffect, useRef } from 'react';
import Live2DViewer, { Live2DViewerRef } from './Live2DViewer';
import { AgentStatus } from '../types';

interface AgentRendererProps {
  modelUrl: string;
  className?: string;
  status: AgentStatus;
  text: string | null;
  audio: string | null;
  emotion: string;
}

const AgentRenderer: React.FC<AgentRendererProps> = ({ 
  modelUrl, 
  className,
  status,
  text,
  audio,
  emotion
}) => {
  const viewerRef = useRef<Live2DViewerRef>(null);

  useEffect(() => {
    if (audio && viewerRef.current) {
      viewerRef.current.playAudio(audio);
    }
  }, [audio]);

  useEffect(() => {
    if (emotion && viewerRef.current) {
      viewerRef.current.expression(emotion);
    }
  }, [emotion]);

  useEffect(() => {
    const handleUserInteraction = () => {
      if (viewerRef.current) {
        viewerRef.current.resumeAudio().catch(console.error);
      }
    };
    window.addEventListener('click', handleUserInteraction, { once: true });
    return () => window.removeEventListener('click', handleUserInteraction);
  }, []);

  return (
    <div className={`relative ${className}`}>
      <Live2DViewer
        ref={viewerRef}
        modelUrl={modelUrl}
        className="w-full h-full"
      />
      {/* Optional: Overlay for status/text */}
      <div className="absolute bottom-4 left-4 right-4 bg-black/50 text-white p-2 rounded backdrop-blur-sm pointer-events-none">
        <div className="text-xs opacity-70 uppercase mb-1">{status}</div>
        {text && <div className="text-sm font-medium">{text}</div>}
      </div>
    </div>
  );
};

export default AgentRenderer;
