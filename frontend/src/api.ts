export type Item = {sku:string; quantity:string; name?:string; category?:string; reorder_level?:string};
export type Day = {date:string; sold_quantity:string; sales_paise:string};
export type CategoryRevenue = {category:string; sales_paise:string};
export type SalesSummary = {days:Day[]; total_sales_paise:string; category_revenue:CategoryRevenue[]; category_total_sales_paise:string; category_complete:boolean; category_note:string};
export type Shop = {shop_id:string; role:'owner'|'editor'|'viewer'};
export type Command = {command_id:string; status:string; result?:{reply?:string;error?:string;ok?:boolean}; proposal?:unknown; proposal_hash?:string; confirmation_expires_at?:string};
export type Preferences = {language?:'en'|'hi'|'mr'; detail?:'brief'|'standard'|'detailed'};
export type Demo = {end_date:string; shops:Record<string,{items:Item[];days:Day[];category_days?:{date:string;category:string;sales_paise:string}[]}>};
export const demoMode = (import.meta.env.VITE_MODE || 'demo') === 'demo';
const base = (import.meta.env.VITE_API_URL || '').replace(/\/$/,'');
const auth = (import.meta.env.VITE_COGNITO_URL || '').replace(/\/$/,'');
const client = import.meta.env.VITE_CLIENT_ID || '';
const redirect = () => location.origin + '/auth/callback';
const key = 'novamind.pkce.v1';
let access = '', expires = 0;
export const signedIn = () => !!access && Date.now() < expires;
function configuration() {
  if (!base || !auth || !client || !base.startsWith('https://') || !auth.startsWith('https://')) throw Error('Live API and Cognito HTTPS settings are required.');
}
const b64 = (a:Uint8Array) => btoa(String.fromCharCode(...a)).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
export async function login() {
  configuration();
  const verifier = b64(crypto.getRandomValues(new Uint8Array(48))), state = b64(crypto.getRandomValues(new Uint8Array(32)));
  const challenge = b64(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier))));
  sessionStorage.setItem(key,JSON.stringify({verifier,state,at:Date.now()}));
  const q = new URLSearchParams({client_id:client,response_type:'code',redirect_uri:redirect(),code_challenge_method:'S256',code_challenge:challenge,state,scope:'openid novamind-retail-api/shops.read novamind-retail-api/inventory.read novamind-retail-api/inventory.write'});
  location.assign(auth+'/oauth2/authorize?'+q);
}
export async function finishLogin() {
  if(location.pathname!=='/auth/callback') return;
  configuration();
  const q=new URLSearchParams(location.search), raw=sessionStorage.getItem(key);
  sessionStorage.removeItem(key); history.replaceState({},'', '/');
  if(!raw || !q.get('code') || q.has('error')) throw Error('Sign-in failed. Please start again.');
  const saved=JSON.parse(raw);
  if(saved.state!==q.get('state') || Date.now()-saved.at>600000) throw Error('Sign-in state expired or invalid.');
  const res=await fetch(auth+'/oauth2/token',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'authorization_code',client_id:client,redirect_uri:redirect(),code:q.get('code')!,code_verifier:saved.verifier}),cache:'no-store'});
  if(!res.ok) throw Error('Token exchange failed.');
  const result=await res.json();
  if(typeof result.access_token!=='string' || !Number.isFinite(result.expires_in) || result.expires_in<=0) throw Error('Invalid sign-in response.');
  access=result.access_token; expires=Date.now()+result.expires_in*1000-15000;
}
export function logout() { access='';expires=0;sessionStorage.removeItem(key);configuration();location.assign(auth+'/logout?'+new URLSearchParams({client_id:client,logout_uri:location.origin+'/'})); }
export async function request<T>(path:string,method='GET',body?:unknown,id?:string,signal?:AbortSignal):Promise<T> {
  configuration(); if(!signedIn()) throw Error('Session expired. Sign in again.');
  const headers:Record<string,string>={Authorization:'Bearer '+access};
  if(body!==undefined) headers['Content-Type']='application/json';
  if(id) headers['Idempotency-Key']=id;
  const res=await fetch(base+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body),signal,cache:'no-store'});
  if(res.status===401){access='';expires=0;throw Error('Session expired. Sign in again.');}
  if(!res.ok) throw Error(`Request failed (${res.status}).`);
  return await res.json() as T;
}
export const shopPath=(shop:string)=>'/v1/shops/'+encodeURIComponent(shop);
export async function inventory(shop:string, signal:AbortSignal) {
  const items:Item[]=[];let cursor:string|null=null;
  for(let i=0;i<100;i++) {
    const page:{items:Item[];next_cursor:string|null}=await request(shopPath(shop)+'/inventory?limit=100'+(cursor?'&cursor='+encodeURIComponent(cursor):''),'GET',undefined,undefined,signal);
    items.push(...page.items); if(!page.next_cursor)return items;cursor=page.next_cursor;
  } throw Error('Inventory pagination limit reached.');
}
export async function poll(shop:string,id:string,signal:AbortSignal,onStatus:(status:string)=>void):Promise<Command> {
  for(let i=0;i<60;i++) {
    const row=await request<Command>(shopPath(shop)+'/commands/'+encodeURIComponent(id),'GET',undefined,undefined,signal);
    onStatus(row.status);if(['COMPLETED','FAILED','AWAITING_CONFIRMATION'].includes(row.status))return row;
    await new Promise<void>(resolve=>setTimeout(resolve,2000)); if(signal.aborted)throw new DOMException('Cancelled','AbortError');
  } throw Error('Still processing. Use Check status with the same command ID; do not resubmit.');
}
export const rupees=(paise:number)=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2}).format(paise/100);
export function indiaDate(){return new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());}
export function daysBefore(date:string,n:number){const d=new Date(date+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-n);return d.toISOString().slice(0,10);}
