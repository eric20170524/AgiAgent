import React, { useEffect, useRef, useState, useCallback } from 'react';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import { Unicode11Addon } from '@xterm/addon-unicode11';
import '@xterm/xterm/css/xterm.css';
import { useI18n } from '../../i18n';
import { Eraser, RotateCcw, Copy, ClipboardPaste, MessageSquarePlus } from 'lucide-react';

interface NativeTerminalProps {
  className?: string;
}

interface ContextMenuState {
  x: number;
  y: number;
  visible: boolean;
}

const isPrintableCode = (code: string): boolean => {
  if (!code) return false;
  return (
    code.startsWith('Key') ||
    code.startsWith('Digit') ||
    code.startsWith('Numpad') ||
    [
      'Comma', 'Period', 'Slash', 'Semicolon', 'Quote',
      'BracketLeft', 'BracketRight', 'Backslash',
      'Minus', 'Equal', 'Backquote', 'Space'
    ].includes(code)
  );
};

export const NativeTerminal: React.FC<NativeTerminalProps> = ({ className }) => {
  const terminalRef = useRef<HTMLDivElement>(null);
  const termInstanceRef = useRef<Terminal | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectFnRef = useRef<(() => void) | null>(null);
  const { t } = useI18n();

  const isComposingRef = useRef(false);
  const pendingEchoBufferRef = useRef<string[]>([]);

  const [contextMenu, setContextMenu] = useState<ContextMenuState>({ x: 0, y: 0, visible: false });

  // Handle click outside to close context menu
  useEffect(() => {
    const handleClick = () => {
      if (contextMenu.visible) {
        setContextMenu(prev => ({ ...prev, visible: false }));
      }
    };
    window.addEventListener('click', handleClick);
    return () => window.removeEventListener('click', handleClick);
  }, [contextMenu.visible]);

  const handleClear = useCallback(() => {
    isComposingRef.current = false;
    pendingEchoBufferRef.current = [];
    if (termInstanceRef.current) {
      termInstanceRef.current.clear();
      termInstanceRef.current.focus();
    }
    setContextMenu(prev => ({ ...prev, visible: false }));
  }, []);

  const handleNewSession = useCallback(() => {
    isComposingRef.current = false;
    pendingEchoBufferRef.current = [];
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send('/new\r');
    }
    if (termInstanceRef.current) {
      termInstanceRef.current.clear();
      termInstanceRef.current.focus();
    }
    setContextMenu(prev => ({ ...prev, visible: false }));
  }, []);

  const handleReset = useCallback(() => {
    isComposingRef.current = false;
    pendingEchoBufferRef.current = [];
    if (termInstanceRef.current) {
      termInstanceRef.current.reset();
      termInstanceRef.current.focus();
    }
    if (reconnectFnRef.current) {
      reconnectFnRef.current();
    }
    setContextMenu(prev => ({ ...prev, visible: false }));
  }, []);

  const handleCopy = useCallback(async () => {
    if (termInstanceRef.current) {
      const selection = termInstanceRef.current.getSelection();
      if (selection) {
        try {
          await navigator.clipboard.writeText(selection);
        } catch (err) {
          console.error('Failed to copy text: ', err);
        }
      }
    }
    setContextMenu(prev => ({ ...prev, visible: false }));
  }, []);

  const handlePaste = useCallback(async () => {
    // Hide context menu immediately
    setContextMenu(prev => ({ ...prev, visible: false }));
    
    // 1. Force focus back to terminal FIRST to satisfy WebView clipboard security
    if (termInstanceRef.current) {
        termInstanceRef.current.focus();
    }
    
    // Allow a tiny macro-task tick for DOM focus to truly settle
    await new Promise(resolve => setTimeout(resolve, 10));

    try {
      // 2. Now read the clipboard (prefer pywebview API to bypass security restrictions, fallback to browser clipboard API)
      let text = '';
      const win = window as any;
      if (win.pywebview && win.pywebview.api && win.pywebview.api.get_clipboard_text) {
        text = await win.pywebview.api.get_clipboard_text();
      } else {
        text = await navigator.clipboard.readText();
      }

      if (text && wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        // Normalize newlines for terminal
        const normalizedText = text.replace(/\r\n/g, '\n').replace(/\n/g, '\r');
        
        // Wrap with bracketed paste sequences if terminal is in bracketed paste mode
        if (termInstanceRef.current && termInstanceRef.current.modes.bracketedPasteMode) {
          wsRef.current.send('\x1b[200~' + normalizedText + '\x1b[201~');
        } else {
          wsRef.current.send(normalizedText);
        }
      }
    } catch (err) {
      console.error('Failed to read clipboard: ', err);
    }
  }, []);


  useEffect(() => {
    if (!terminalRef.current) return;

    const term = new Terminal({
      theme: {
        background: '#0f172a', // slate-900
        foreground: '#f8fafc', // slate-50
        cursor: '#cbd5e1',     // slate-300
      },
      fontFamily: 'Menlo, Monaco, "Courier New", monospace',
      fontSize: 14,
      cursorBlink: true,
      convertEol: true,
      allowProposedApi: true,
    });

    termInstanceRef.current = term;

    const fitAddon = new FitAddon();
    term.loadAddon(fitAddon);

    try {
      const unicode11Addon = new Unicode11Addon();
      term.loadAddon(unicode11Addon);
      term.unicode.activeVersion = '11';
    } catch (e) {
      console.error("Failed to load unicode11 addon:", e);
    }

    
    term.open(terminalRef.current);
    fitAddon.fit();

    // === 新增：支持 PuTTY 风格的自动复制 ===
    term.onSelectionChange(() => {
      const selection = term.getSelection();
      if (selection) {
        navigator.clipboard.writeText(selection).catch(err => {
          console.error('Failed to copy text: ', err);
        });
      }
    });

    // === 修改：支持右键菜单 ===
    term.element?.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      // Ensure the menu doesn't go off-screen roughly
      const menuWidth = 150;
      const menuHeight = 150;
      const x = Math.min(e.clientX, window.innerWidth - menuWidth);
      const y = Math.min(e.clientY, window.innerHeight - menuHeight);
      
      setContextMenu({
        x,
        y,
        visible: true,
      });
    });

    const pasteFromClipboard = async () => {
      try {
        let text = '';
        const win = window as any;
        if (win.pywebview && win.pywebview.api && win.pywebview.api.get_clipboard_text) {
          text = await win.pywebview.api.get_clipboard_text();
        } else {
          text = await navigator.clipboard.readText();
        }
        
        if (text && wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
          const normalizedText = text.replace(/\r\n/g, '\n').replace(/\n/g, '\r');
          if (term.modes.bracketedPasteMode) {
            wsRef.current.send('\x1b[200~' + normalizedText + '\x1b[201~');
          } else {
            wsRef.current.send(normalizedText);
          }
        }
      } catch (err) {
        console.error('Failed to read clipboard in shortcut paste: ', err);
      }
    };

    // === 支持快捷键拦截与中文标点双向无序主动桥接 ===
    let lastKeyDownBypassed = false;
    let pendingInputData: string | null = null;

    const keyHandler = (e: any) => {
      // Reset by default for keydown events
      if (e.type === 'keydown') {
        lastKeyDownBypassed = false;
      }

      // 特殊处理 Shift 组合键输入：
      // 当用户在中文输入法下使用 Shift + 键输入中文字符/标点（例如 Shift + , 输入《）时，
      // 浏览器（特别是 macOS 上的 Safari/WKWebView）可能会产生 keydown、keypress、keyup 等事件。
      // 此时 e.key 可能是 "Process"（由于输入法拦截），且 e.keyCode 可能是 229。
      // 为了不让 xterm.js 拦截和阻止这些事件，如果修饰键只有 Shift 且按键是可打印的物理键（或 key.length === 1），
      // 我们直接返回 false，让浏览器和原生输入法完全掌控整个事件流，从而完美支持中文输入法下的 Shift 字符及标点输入。
      // 必须将此判断放在 e.isComposing / keyCode === 229 的判断之前，因为 IME 触发时 key/keyCode 会被重写为 Process/229。
      if (e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
        if (isPrintableCode(e.code) || (e.key && e.key.length === 1)) {
          if (e.type === 'keydown') {
            lastKeyDownBypassed = true;
            
            if (pendingInputData) {
              if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
                wsRef.current.send(pendingInputData);
              }
              pendingInputData = null;
            }
          }
          return false;
        }
      }

      // If this is a keydown that is NOT bypassed, clear pendingInputData to prevent double-sending
      if (e.type === 'keydown') {
        pendingInputData = null;
      }

      // 解决中文输入法 (IME) 吞字问题：当正在拼写组合时，由 xterm.js 处理键盘合成，不应当拦截
      if (e.isComposing || e.keyCode === 229) {
         return true; // Return true tells xterm to handle it normally
      }

      if (e.type === 'keydown') {
        const isMac = navigator.userAgent.includes('Mac');
        
        if (isMac) {
          if (e.metaKey && e.key === 'c') {
            const selection = term.getSelection();
            if (selection) {
              navigator.clipboard.writeText(selection).catch(err => console.error(err));
            }
            return false;
          }
          if (e.metaKey && e.key === 'v') {
            pasteFromClipboard();
            return false;
          }
        } else {
          // Windows / Linux
          if (e.ctrlKey && e.key === 'c') {
            const selection = term.getSelection();
            if (selection) {
              navigator.clipboard.writeText(selection).catch(err => console.error(err));
            } else {
              if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
                wsRef.current.send('\x03');
              }
            }
            return false;
          }
          if (e.ctrlKey && e.key === 'v') {
            pasteFromClipboard();
            return false;
          }
        }
      }
      return true;
    };

    term.attachCustomKeyEventHandler(keyHandler);

    // 监听 input 事件，用于协同完成无序状态下中文特殊符号的精确主动路由
    const handleInput = (evt: any) => {
      if (evt.data && !evt.isComposing && !isComposingRef.current) {
        if (lastKeyDownBypassed) {
          if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(evt.data);
          }
          lastKeyDownBypassed = false;
        } else {
          pendingInputData = evt.data;
        }
      }
    };

    const handleCompositionStart = () => {
      isComposingRef.current = true;
    };

    const handleCompositionEnd = () => {
      isComposingRef.current = false;
      // Delay flushing the buffer slightly to allow xterm.js and the browser to finish committing the text
      setTimeout(() => {
        if (!isComposingRef.current && termInstanceRef.current) {
          while (pendingEchoBufferRef.current.length > 0) {
            const text = pendingEchoBufferRef.current.shift();
            if (text !== undefined) {
              termInstanceRef.current.write(text);
            }
          }
        }
      }, 20);
    };

    const textarea = term.textarea;
    if (textarea) {
      textarea.addEventListener('compositionstart', handleCompositionStart);
      textarea.addEventListener('compositionend', handleCompositionEnd);
    }

    const targetElement = term.textarea || term.element;
    if (targetElement) {
      targetElement.addEventListener('input', handleInput);
    }


    // 动态获取后端端口 (通过 PyWebView 注入的 JS API，或默认 18000)
    let currentPort = 18000;
    
    const win = window as any;
    if (win.pywebview && win.pywebview.api) {
      win.pywebview.api.get_backend_port().then((p: number) => {
         currentPort = p;
         connectWS(p);
      }).catch(() => connectWS(currentPort));
    } else {
      // 浏览器环境
      connectWS(currentPort);
    }

    reconnectFnRef.current = () => {
      connectWS(currentPort);
    };

    function connectWS(port: number | string) {
        if (wsRef.current) {
          // 清理旧的连接监听器以防重复
          wsRef.current.onopen = null;
          wsRef.current.onmessage = null;
          wsRef.current.onclose = null;
          wsRef.current.onerror = null;
          wsRef.current.close();
        }
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const host = window.location.hostname || 'localhost';
        const wsUrl = `${protocol}//${host}:${port}/api/v1/nanobot/terminal/ws`;
        
        const ws = new WebSocket(wsUrl);
        ws.binaryType = 'arraybuffer'; // Enable binary passthrough
        wsRef.current = ws;

        const decoder = new TextDecoder('utf-8', { fatal: false });

        ws.onopen = () => {
          if (termInstanceRef.current) {
            termInstanceRef.current.focus();
            // 发送初始窗口大小
            ws.send(JSON.stringify({
              type: 'resize',
              cols: termInstanceRef.current.cols,
              rows: termInstanceRef.current.rows
            }));
          }
        };

        const writeToTerminal = (text: string) => {
          if (termInstanceRef.current) {
            if (isComposingRef.current) {
              pendingEchoBufferRef.current.push(text);
            } else {
              termInstanceRef.current.write(text);
            }
          }
        };

        ws.onmessage = (event) => {
          if (termInstanceRef.current) {
            if (event.data instanceof ArrayBuffer) {
              const text = decoder.decode(event.data, { stream: true });
              writeToTerminal(text);
            } else if (event.data instanceof Blob) {
               // Fallback if Blob comes through somehow despite setting arraybuffer
               event.data.arrayBuffer().then(buffer => {
                  const text = decoder.decode(buffer, { stream: true });
                  writeToTerminal(text);
               });
            } else {
              // Fallback for text
              writeToTerminal(event.data);
            }
          }
        };
        
        ws.onclose = () => {
          if (termInstanceRef.current) {
             termInstanceRef.current.write('\r\n\x1b[31m[Terminal connection closed]\x1b[0m\r\n');
          }
        };

        // 避免重复绑定 term 的事件，检查是否已经绑定过了
        // 因为 connectWS 可能被多次调用，我们需要确保不会多次注册 term.onData
        // 但是 term.onData 返回一个 IDisposable，可以取消注册。这里最简单的方式是
        // 在发消息时检查当前的 wsRef.current 是否处于 OPEN 状态。
    }
    
    // The connectWSRef logic was removed, so just use connectWS directly.

    const setupConsoleRedirect = () => {
      const win = window as any;
      if (win.pywebview && win.pywebview.api && win.pywebview.api.log_js) {
        if ((window as any).__consoleRedirected) return;
        (window as any).__consoleRedirected = true;

        const originalLog = console.log;
        const originalWarn = console.warn;
        const originalError = console.error;

        const formatArgs = (args: any[]) => {
          return args.map(arg => {
            if (arg === null) return 'null';
            if (arg === undefined) return 'undefined';
            if (typeof arg === 'object') {
              try { return JSON.stringify(arg); } catch (e) { return String(arg); }
            }
            return String(arg);
          }).join(' ');
        };

        console.log = (...args) => {
          originalLog.apply(console, args);
          try {
            win.pywebview.api.log_js('info', formatArgs(args));
          } catch(e) {}
        };

        console.warn = (...args) => {
          originalWarn.apply(console, args);
          try {
            win.pywebview.api.log_js('warn', formatArgs(args));
          } catch(e) {}
        };

        console.error = (...args) => {
          originalError.apply(console, args);
          try {
            win.pywebview.api.log_js('error', formatArgs(args));
          } catch(e) {}
        };

        console.log("[Console Redirect] Frontend console successfully redirected to backend!");
      }
    };

    const initWS = () => {
      setupConsoleRedirect();
      if (win.pywebview && win.pywebview.api && win.pywebview.api.get_backend_port) {
        win.pywebview.api.get_backend_port().then((p: number) => {
           connectWS(p);
        }).catch(() => {
           connectWS(window.location.port || 18000);
        });
      } else {
        // Fallback for browser / local dev
        connectWS(window.location.port || 18000);
      }
    };

    if (win.pywebview && win.pywebview.api) {
      initWS();
    } else {
      let isReady = false;
      const handlePyWebViewReady = () => {
        isReady = true;
        initWS();
        window.removeEventListener('pywebviewready', handlePyWebViewReady);
      };
      window.addEventListener('pywebviewready', handlePyWebViewReady);
      
      // Fallback timeout in case we are just in a normal browser
      setTimeout(() => {
        if (!isReady && !wsRef.current) {
          window.removeEventListener('pywebviewready', handlePyWebViewReady);
          initWS();
        }
      }, 500);
    }

    const dataDisposable = term.onData((data) => {
      if (isComposingRef.current) return;
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.send(data);
      }
    });

    const resizeDisposable = term.onResize((size) => {
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({
          type: 'resize',
          cols: size.cols,
          rows: size.rows
        }));
      }
    });

    const handleResize = () => {
      fitAddon.fit();
    };

    window.addEventListener('resize', handleResize);

    return () => {
      window.removeEventListener('resize', handleResize);
      if (textarea) {
        textarea.removeEventListener('compositionstart', handleCompositionStart);
        textarea.removeEventListener('compositionend', handleCompositionEnd);
      }
      if (targetElement) {
        targetElement.removeEventListener('input', handleInput);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
      dataDisposable.dispose();
      resizeDisposable.dispose();
      term.dispose();
      termInstanceRef.current = null;
    };
  }, []);

  const handleDragOver = useCallback((e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
  }, []);

  const handleDrop = useCallback((e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const file = e.dataTransfer.files[0];
      const anyFile = file as any;
      const filePath = anyFile.path || anyFile.webkitRelativePath || file.name;
      if (filePath && wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        // Enclose path in quotes if it contains spaces
        const finalPath = filePath.includes(' ') ? `"${filePath}" ` : `${filePath} `;
        wsRef.current.send(finalPath);
        if (termInstanceRef.current) {
          termInstanceRef.current.focus();
        }
      }
    }
  }, []);

  return (
    <div 
      className={`w-full h-full bg-slate-900 rounded-lg overflow-hidden flex flex-col shadow-inner border border-slate-700 relative ${className || ''}`}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
    >
      <div className="flex items-center justify-between px-4 py-2 bg-slate-800 border-b border-slate-700">
         <span className="text-xs font-semibold text-slate-300 flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-green-500 animate-pulse"></span>
            {t('chat.terminalName')}
         </span>
         <div className="flex items-center gap-2">
           <button
             onClick={handleNewSession}
             className="text-slate-400 hover:text-slate-200 transition-colors p-1 rounded hover:bg-slate-700"
             title={t('chat.terminalNewSession')}
           >
             <MessageSquarePlus size={14} />
           </button>
           <button
             onClick={handleClear}
             className="text-slate-400 hover:text-slate-200 transition-colors p-1 rounded hover:bg-slate-700"
             title={t('chat.terminalClear')}
           >
             <Eraser size={14} />
           </button>
           <button
             onClick={handleReset}
             className="text-slate-400 hover:text-slate-200 transition-colors p-1 rounded hover:bg-slate-700"
             title={t('chat.terminalReset')}
           >
             <RotateCcw size={14} />
           </button>
         </div>
      </div>
      <div ref={terminalRef} className="flex-1 p-2 pb-6 overflow-hidden" data-testid="xterm-container" />
      
      {contextMenu.visible && (
        <div 
          className="fixed z-50 bg-slate-800 border border-slate-600 rounded-md shadow-xl py-1 min-w-[140px] text-sm text-slate-300"
          style={{ top: contextMenu.y, left: contextMenu.x }}
        >
          <button 
            onClick={handleCopy}
            className="w-full text-left px-4 py-2 hover:bg-slate-700 hover:text-slate-100 flex items-center gap-3 transition-colors"
          >
            <Copy size={14} />
            {t('chat.terminalCopy')}
          </button>
          <button 
            onClick={handlePaste}
            className="w-full text-left px-4 py-2 hover:bg-slate-700 hover:text-slate-100 flex items-center gap-3 transition-colors"
          >
            <ClipboardPaste size={14} />
            {t('chat.terminalPaste')}
          </button>
          <div className="h-px bg-slate-700 my-1"></div>
          <button 
            onClick={handleNewSession}
            className="w-full text-left px-4 py-2 hover:bg-slate-700 hover:text-slate-100 flex items-center gap-3 transition-colors"
          >
            <MessageSquarePlus size={14} />
            {t('chat.terminalNewSession')}
          </button>
          <button 
            onClick={handleClear}
            className="w-full text-left px-4 py-2 hover:bg-slate-700 hover:text-slate-100 flex items-center gap-3 transition-colors"
          >
            <Eraser size={14} />
            {t('chat.terminalClear')}
          </button>
          <button 
            onClick={handleReset}
            className="w-full text-left px-4 py-2 hover:bg-slate-700 hover:text-slate-100 flex items-center gap-3 transition-colors"
          >
            <RotateCcw size={14} />
            {t('chat.terminalReset')}
          </button>
        </div>
      )}
    </div>
  );
};