import React, { useState, useEffect } from 'react';
import { toolService, Tool } from '../services/toolService';
import { Plus, Edit2, Trash2, Save, X } from 'lucide-react';
import { motion } from 'motion/react';

export default function Tools() {
  const [tools, setTools] = useState<Tool[]>([]);
  const [isEditing, setIsEditing] = useState<string | null>(null);
  const [newTool, setNewTool] = useState<Partial<Tool> | null>(null);
  const [editForm, setEditForm] = useState<Partial<Tool>>({});

  useEffect(() => {
    loadTools();
  }, []);

  const loadTools = async () => {
    try {
      const data = await toolService.getTools();
      setTools(data);
    } catch (error) {
      console.error('Failed to load tools', error);
    }
  };

  const handleDelete = async (id: string) => {
    if (confirm('Are you sure you want to delete this tool?')) {
      await toolService.deleteTool(id);
      loadTools();
    }
  };

  const handleEdit = (tool: Tool) => {
    setIsEditing(tool.id);
    setEditForm(tool);
  };

  const handleSave = async () => {
    if (isEditing && editForm) {
      await toolService.updateTool(isEditing, editForm);
      setIsEditing(null);
      loadTools();
    }
  };

  const handleCreate = async () => {
    if (newTool && newTool.name && newTool.entryUrl) {
      await toolService.createTool(newTool as Tool);
      setNewTool(null);
      loadTools();
    }
  };

  return (
    <div className="p-8 max-w-7xl mx-auto">
      <div className="flex justify-between items-center mb-8">
        <h1 className="text-3xl font-bold text-gray-900">Toolbox Management</h1>
        <button
          onClick={() => setNewTool({ name: '', description: '', entryUrl: '', isActive: true })}
          className="flex items-center gap-2 bg-black text-white px-4 py-2 rounded-lg hover:bg-gray-800 transition-colors"
        >
          <Plus size={20} />
          Add Tool
        </button>
      </div>

      {newTool && (
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white p-6 rounded-xl shadow-md mb-8 border border-gray-100"
        >
          <h2 className="text-xl font-semibold mb-4">New Tool</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <input
              placeholder="Name"
              className="border p-2 rounded-md"
              value={newTool.name}
              onChange={(e) => setNewTool({ ...newTool, name: e.target.value })}
            />
            <input
              placeholder="Entry URL (e.g., /apps/my-tool)"
              className="border p-2 rounded-md"
              value={newTool.entryUrl}
              onChange={(e) => setNewTool({ ...newTool, entryUrl: e.target.value })}
            />
            <input
              placeholder="Description"
              className="border p-2 rounded-md md:col-span-2"
              value={newTool.description}
              onChange={(e) => setNewTool({ ...newTool, description: e.target.value })}
            />
          </div>
          <div className="flex justify-end gap-2 mt-4">
            <button
              onClick={() => setNewTool(null)}
              className="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded-md"
            >
              Cancel
            </button>
            <button
              onClick={handleCreate}
              className="px-4 py-2 bg-black text-white rounded-md hover:bg-gray-800"
            >
              Create
            </button>
          </div>
        </motion.div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {tools.map((tool) => (
          <motion.div
            key={tool.id}
            layout
            className="bg-white p-6 rounded-xl shadow-sm border border-gray-200 hover:shadow-md transition-shadow"
          >
            {isEditing === tool.id ? (
              <div className="space-y-3">
                <input
                  className="w-full border p-2 rounded-md font-bold"
                  value={editForm.name}
                  onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                />
                <textarea
                  className="w-full border p-2 rounded-md text-sm"
                  value={editForm.description}
                  onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
                />
                <input
                  className="w-full border p-2 rounded-md text-xs font-mono"
                  value={editForm.entryUrl}
                  onChange={(e) => setEditForm({ ...editForm, entryUrl: e.target.value })}
                />
                <div className="flex justify-end gap-2 mt-2">
                  <button onClick={() => setIsEditing(null)} className="p-2 text-gray-500 hover:bg-gray-100 rounded-full">
                    <X size={18} />
                  </button>
                  <button onClick={handleSave} className="p-2 text-green-600 hover:bg-green-50 rounded-full">
                    <Save size={18} />
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="flex justify-between items-start mb-2">
                  <h3 className="text-lg font-bold text-gray-900">{tool.name}</h3>
                  <div className="flex gap-1">
                    <button
                      onClick={() => handleEdit(tool)}
                      className="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-md transition-colors"
                    >
                      <Edit2 size={16} />
                    </button>
                    <button
                      onClick={() => handleDelete(tool.id)}
                      className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-md transition-colors"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
                <p className="text-gray-600 text-sm mb-4 min-h-[40px]">{tool.description}</p>
                <div className="flex items-center justify-between mt-4 pt-4 border-t border-gray-100">
                  <code className="text-xs bg-gray-100 px-2 py-1 rounded text-gray-500 font-mono truncate max-w-[150px]">
                    {tool.entryUrl}
                  </code>
                  <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${tool.isActive ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'}`}>
                    {tool.isActive ? 'Active' : 'Inactive'}
                  </span>
                </div>
              </>
            )}
          </motion.div>
        ))}
      </div>
    </div>
  );
}
