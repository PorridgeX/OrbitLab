"use strict";
importScripts("pyodide.js");
let dispatch;
async function boot(){
  const py=await loadPyodide({indexURL:new URL(".",self.location.href).href});
  const archive=await fetch("engine.zip");
  if(!archive.ok)throw Error("缺少判定引擎");
  py.unpackArchive(new Uint8Array(await archive.arrayBuffer()),"zip",{extractDir:"/app"});
  py.runPython("import sys; sys.path.insert(0,'/app')\nfrom mobile import dispatch");
  dispatch=py.globals.get("dispatch");
}
self.onmessage=async({data})=>{
  try{
    if(!dispatch)await boot();
    self.postMessage(dispatch(JSON.stringify(data)));
  }catch(error){
    self.postMessage(JSON.stringify({error:error.message}));
  }
};
