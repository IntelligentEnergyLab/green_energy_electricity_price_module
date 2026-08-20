import { env } from "cloudflare:workers";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  try {
    const form=await request.formData(); const file=form.get("file");
    if(!(file instanceof File)) return Response.json({error:"请选择证据文件"},{status:400});
    if(file.size>5*1024*1024) return Response.json({error:"演示环境单文件不超过5MB"},{status:400});
    const id=`EVD-${Date.now()}`; const bytes=await file.arrayBuffer();
    const sha=[...new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))].map(x=>x.toString(16).padStart(2,"0")).join("");
    const key=`evidence/${id}/${file.name}`; await env.EVIDENCE.put(key,bytes,{httpMetadata:{contentType:file.type||"application/octet-stream"}});
    await env.DB.prepare("INSERT INTO evidence_document VALUES (?,?,?,?,?,?,?,?,?)").bind(id,String(form.get("entityType")||"GENERAL"),String(form.get("entityId")||"MODULE6"),file.name,`r2://${key}`,sha,"USER_UPLOAD",new Date().toISOString(),1).run();
    return Response.json({ok:true,id,sha256:sha,uri:`r2://${key}`});
  } catch(error){ return Response.json({error:error instanceof Error?error.message:"上传失败"},{status:500}); }
}
