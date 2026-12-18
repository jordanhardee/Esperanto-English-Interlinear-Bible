const {app,BrowserWindow,ipcMain,dialog,shell}=require('electron');
const fs=require('node:fs/promises'),path=require('node:path');
let window,files=new Map();
const settings=()=>path.join(app.getPath('userData'),'audio-folder.json');
const bundledRoot=()=>process.env.BIBLIO_ROOT||(!process.defaultApp&&app.isPackaged?(process.platform==='darwin'?path.resolve(process.execPath,'../../../..'):path.dirname(process.execPath)):path.resolve(__dirname,'..'));
async function scan(root){
 const list=[];
 async function walk(dir){let entries;try{entries=await fs.readdir(dir,{withFileTypes:true})}catch{return}
 for(const entry of entries){let full=path.join(dir,entry.name);if(entry.isDirectory())await walk(full);else if(entry.isFile()&&/\.mp3$/i.test(entry.name)){const id=String(files.size);files.set(id,full);list.push({id,name:entry.name})}}}
 files.clear();await walk(root);return list;
}
app.whenReady().then(async()=>{
 window=new BrowserWindow({width:920,height:900,minWidth:350,webPreferences:{preload:path.join(__dirname,'preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true}});
 window.webContents.setWindowOpenHandler(({url})=>{if(/^https?:/.test(url))shell.openExternal(url);return{action:'deny'}});
 window.webContents.on('will-navigate',(event,url)=>{if(!url.startsWith('file:')){event.preventDefault();if(/^https?:/.test(url))shell.openExternal(url)}});
 ipcMain.handle('audio:list',async(event,choose)=>{if(event.sender!==window.webContents)throw Error('Invalid sender');
 let root=path.join(bundledRoot(),'audio');
 try{root=JSON.parse(await fs.readFile(settings(),'utf8')).root}catch{}
 if(choose){const result=await dialog.showOpenDialog(window,{properties:['openDirectory'],defaultPath:root});if(!result.canceled){root=result.filePaths[0];await fs.mkdir(app.getPath('userData'),{recursive:true});await fs.writeFile(settings(),JSON.stringify({root}))}}
 return scan(root);
 });
 ipcMain.handle('audio:read',async(event,id)=>{if(event.sender!==window.webContents||!files.has(id))throw Error('Invalid track');let file=files.get(id);if((await fs.stat(file)).size>80_000_000)throw Error('Track too large');return fs.readFile(file)});
 await window.loadFile(path.join(__dirname,'site','Interactive.html'));
});
app.on('window-all-closed',()=>app.quit());
