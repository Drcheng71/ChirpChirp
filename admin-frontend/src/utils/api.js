export async function api(url, method = 'GET', body = null) {
  const token = localStorage.getItem('admin_token');
  const opts = { method, headers: {} };
  
  if (token) {
    opts.headers['Authorization'] = 'Bearer ' + token;
  }
  
  if (body && method !== 'GET') {
    if (body instanceof FormData) {
      opts.body = body;
    } else {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
  }
  
  const resp = await fetch(url, opts);
  const data = await resp.json();
  
  if (resp.status === 401) {
    localStorage.removeItem('admin_token');
    window.location.href = '/login';
    throw new Error('登录已过期');
  }
  
  if (data.code !== 200) {
    throw new Error(data.message || '请求失败');
  }
  return data;
}
