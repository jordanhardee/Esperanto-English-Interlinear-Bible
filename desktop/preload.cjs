const {contextBridge,ipcRenderer}=require('electron')
contextBridge.exposeInMainWorld('biblioAudio',{list:choose=>ipcRenderer.invoke('audio:list',Boolean(choose)),read:id=>ipcRenderer.invoke('audio:read',String(id))})
