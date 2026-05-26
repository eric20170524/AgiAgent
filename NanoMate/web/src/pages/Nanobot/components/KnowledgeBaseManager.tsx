import React, { useState, useEffect } from 'react';
import { FileText, Upload, Trash2, Search, RefreshCw, File, Activity, Eye } from 'lucide-react';
import axios from 'axios';

interface DocMetadata {
    id: number;
    file_name: string;
    file_path: string;
    source_exists?: boolean;
    status: string;
    chunk_count: number;
    progress?: number;
    stage?: string;
    error_message?: string;
    last_updated: string;
}

interface DocsManagerProps {
    bencaoApiUrl: string;
    isServiceRunning: boolean;
}

const KnowledgeBaseManager: React.FC<DocsManagerProps> = ({ bencaoApiUrl, isServiceRunning }) => {
    const [documents, setDocuments] = useState<DocMetadata[]>([]);
    const [isLoading, setIsLoading] = useState(false);
    const [searchQuery, setSearchQuery] = useState('');

    const fetchDocuments = async () => {
        if (!isServiceRunning) return;
        setIsLoading(true);
        try {
            const res = await axios.get(`${bencaoApiUrl}/docs/list`);
            setDocuments(res.data);
        } catch (error) {
            console.error("Failed to fetch documents:", error);
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        fetchDocuments();
        
        // Polling if there are pending/processing docs
        const interval = setInterval(() => {
            setDocuments(prevDocs => {
                if (prevDocs.some(d => d.status === 'Pending' || d.status === 'Processing')) {
                    fetchDocuments();
                }
                return prevDocs;
            });
        }, 3000);
        return () => clearInterval(interval);
    }, [isServiceRunning, bencaoApiUrl]);

    const handleImport = async () => {
        try {
            const win = window as any;
            if (win.pywebview && win.pywebview.api && win.pywebview.api.select_local_files) {
                const res = await win.pywebview.api.select_local_files();
                if (res.status === 'success' && res.files && res.files.length > 0) {
                    await axios.post(`${bencaoApiUrl}/docs/import`, {
                        file_paths: res.files
                    });
                    fetchDocuments();
                }
            } else {
                alert("File selection requires desktop environment.");
            }
        } catch (error) {
            console.error("Failed to import documents:", error);
        }
    };

    const handleDelete = async (id: number) => {
        if (!confirm("确定要移除该文档及其向量数据吗？此操作不可恢复。")) return;
        
        try {
            await axios.delete(`${bencaoApiUrl}/docs/${id}`);
            fetchDocuments();
        } catch (error) {
            console.error("Failed to delete document:", error);
            alert("删除失败，请检查服务日志。");
        }
    };

    const handleReindex = async (id: number) => {
        try {
            await axios.post(`${bencaoApiUrl}/docs/${id}/reindex`);
            fetchDocuments();
        } catch (error) {
            console.error("Failed to reindex document:", error);
            alert("重建索引失败，请检查服务日志。");
        }
    };

    const handleOpenSource = async (doc: DocMetadata) => {
        if (doc.source_exists === false) {
            alert(`源文件不存在或已被移动：\n${doc.file_path}`);
            return;
        }

        const win = window as any;
        const bridge = win.pywebview?.api;
        const openFile = bridge?.open_local_file || bridge?.open_workspace_file;
        if (!openFile) {
            alert("查看原始文件需要在桌面客户端中使用。");
            return;
        }

        try {
            const res = bridge.open_local_file
                ? await bridge.open_local_file(doc.file_path)
                : await openFile(doc.file_path);
            if (res?.status === 'error') {
                alert(`无法打开源文件：\n${res.error || doc.file_path}`);
                fetchDocuments();
            }
        } catch (error) {
            console.error("Failed to open source file:", error);
            alert("无法打开源文件，请检查文件是否仍在原路径。");
            fetchDocuments();
        }
    };

    const filteredDocs = documents.filter(d => d.file_name.toLowerCase().includes(searchQuery.toLowerCase()));

    const getStatusLabel = (status: string) => {
        switch (status) {
            case 'Success':
                return '已完成';
            case 'Failed':
                return '失败';
            case 'Processing':
                return '处理中';
            case 'Pending':
                return '排队中';
            default:
                return status;
        }
    };

    const getProgress = (doc: DocMetadata) => {
        if (doc.status === 'Success') return 100;
        if (doc.status === 'Failed') return doc.progress ?? 0;
        return Math.max(0, Math.min(100, doc.progress ?? 0));
    };

    return (
        <div className="flex flex-col h-full bg-slate-50 p-6 overflow-hidden">
            <div className="flex justify-between items-center mb-6">
                <div>
                    <h2 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
                        <FileText className="text-indigo-600" /> 文档资源库
                    </h2>
                    <p className="text-sm text-slate-500 mt-1">管理导入本地的非结构化医疗文档（PDF/Word/MD），建立混合图谱检索库。</p>
                </div>
                
                <div className="flex items-center gap-3">
                    <button 
                        onClick={fetchDocuments} 
                        disabled={isLoading || !isServiceRunning}
                        className="p-2 text-slate-500 hover:bg-slate-200 rounded-lg transition-colors disabled:opacity-50"
                        title="刷新列表"
                    >
                        <RefreshCw size={18} className={isLoading ? "animate-spin" : ""} />
                    </button>
                    <button 
                        onClick={handleImport}
                        disabled={!isServiceRunning}
                        className="flex items-center gap-2 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg transition-colors shadow-sm disabled:opacity-50"
                    >
                        <Upload size={16} /> 导入本地文档
                    </button>
                </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-xl flex-1 flex flex-col min-h-0 overflow-hidden shadow-sm">
                <div className="p-4 border-b border-slate-100 flex justify-between items-center bg-slate-50/50">
                    <div className="relative w-64">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" size={16} />
                        <input 
                            type="text" 
                            placeholder="搜索文档名称..."
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            className="w-full pl-9 pr-4 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-all"
                        />
                    </div>
                    <div className="text-sm text-slate-500 font-medium">
                        共 {filteredDocs.length} 个文件
                    </div>
                </div>

                <div className="flex-1 overflow-auto custom-scrollbar p-0">
                    {!isServiceRunning ? (
                        <div className="h-full flex flex-col items-center justify-center text-slate-400">
                            <Activity size={48} className="mb-4 opacity-20" />
                            <p>请先在主界面启动本地服务</p>
                        </div>
                    ) : documents.length === 0 ? (
                        <div className="h-full flex flex-col items-center justify-center text-slate-400">
                            <File size={48} className="mb-4 opacity-20" />
                            <p>知识库空空如也，点击右上角导入文档</p>
                        </div>
                    ) : (
                        <table className="w-full text-left border-collapse">
                            <thead>
                                <tr className="bg-slate-50/80 text-xs uppercase tracking-wider text-slate-500 font-semibold sticky top-0 backdrop-blur-md z-10 shadow-sm border-b border-slate-200">
                                    <th className="p-4 font-medium rounded-tl-lg">文件名</th>
                                    <th className="p-4 font-medium">状态</th>
                                    <th className="p-4 font-medium">切片数</th>
                                    <th className="p-4 font-medium">最后更新</th>
                                    <th className="p-4 font-medium text-right rounded-tr-lg w-36">操作</th>
                                </tr>
                            </thead>
                            <tbody className="text-sm divide-y divide-slate-100">
                                {filteredDocs.map((doc) => (
                                    <tr key={doc.id} className="hover:bg-slate-50 transition-colors group">
                                        <td className="p-4 text-slate-800 font-medium max-w-xs" title={doc.file_path}>
                                            <div className="flex items-start gap-2 min-w-0">
                                                <FileText size={16} className="text-slate-400 flex-shrink-0 mt-0.5" />
                                                <div className="min-w-0">
                                                    <button
                                                        type="button"
                                                        onClick={() => handleOpenSource(doc)}
                                                        className="block max-w-full truncate text-left hover:text-indigo-600 transition-colors"
                                                        title={doc.source_exists === false ? '源文件不存在或已被移动' : '查看原始文件'}
                                                    >
                                                        {doc.file_name}
                                                    </button>
                                                    <div className={`mt-1 truncate text-xs font-normal ${doc.source_exists === false ? 'text-rose-500' : 'text-slate-400'}`}>
                                                        {doc.source_exists === false ? '源文件不存在：' : ''}{doc.file_path}
                                                    </div>
                                                </div>
                                            </div>
                                        </td>
                                        <td className="p-4 min-w-56">
                                            <div className="space-y-2">
                                                <div className="flex items-center gap-2">
                                                    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${
                                                        doc.status === 'Success' ? 'bg-emerald-50 text-emerald-700 border-emerald-200' :
                                                        doc.status === 'Failed' ? 'bg-rose-50 text-rose-700 border-rose-200' :
                                                        'bg-amber-50 text-amber-700 border-amber-200'
                                                    }`}>
                                                        {getStatusLabel(doc.status)}
                                                    </span>
                                                    {(doc.status === 'Pending' || doc.status === 'Processing') && (
                                                        <span className="text-xs text-slate-500 tabular-nums">{getProgress(doc)}%</span>
                                                    )}
                                                </div>
                                                {(doc.status === 'Pending' || doc.status === 'Processing') && (
                                                    <div className="space-y-1">
                                                        <div className="h-1.5 w-full max-w-64 overflow-hidden rounded-full bg-slate-200">
                                                            <div
                                                                className="h-full rounded-full bg-indigo-500 transition-all duration-500"
                                                                style={{ width: `${getProgress(doc)}%` }}
                                                            />
                                                        </div>
                                                        <div className="text-xs text-slate-500 truncate max-w-64" title={doc.stage || ''}>
                                                            {doc.stage || '等待处理'}
                                                        </div>
                                                    </div>
                                                )}
                                                {doc.status === 'Failed' && doc.error_message && (
                                                    <div className="text-xs text-rose-600 truncate max-w-64" title={doc.error_message}>
                                                        {doc.error_message}
                                                    </div>
                                                )}
                                            </div>
                                        </td>
                                        <td className="p-4 text-slate-600">
                                            {doc.chunk_count || '-'}
                                        </td>
                                        <td className="p-4 text-slate-500">
                                            {new Date(doc.last_updated).toLocaleString()}
                                        </td>
                                        <td className="p-4 text-right">
                                            <div className="flex justify-end gap-1 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity">
                                                <button
                                                    onClick={() => handleOpenSource(doc)}
                                                    className={`p-1.5 rounded-md transition-colors ${
                                                        doc.source_exists === false
                                                            ? 'text-rose-400 hover:text-rose-600 hover:bg-rose-50'
                                                            : 'text-slate-400 hover:text-indigo-600 hover:bg-indigo-50'
                                                    }`}
                                                    title={doc.source_exists === false ? '源文件不存在或已被移动' : '查看原始文件'}
                                                >
                                                    <Eye size={16} />
                                                </button>
                                                <button
                                                    onClick={() => handleReindex(doc.id)}
                                                    disabled={!isServiceRunning || doc.status === 'Pending' || doc.status === 'Processing'}
                                                    className="p-1.5 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded-md transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                                                    title="重建文档索引"
                                                >
                                                    <RefreshCw size={16} />
                                                </button>
                                                <button 
                                                    onClick={() => handleDelete(doc.id)}
                                                    className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-md transition-colors"
                                                    title="移除文档及切片"
                                                >
                                                    <Trash2 size={16} />
                                                </button>
                                            </div>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    )}
                </div>
            </div>
        </div>
    );
};

export default KnowledgeBaseManager;
