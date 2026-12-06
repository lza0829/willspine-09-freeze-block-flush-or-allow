const BASE = "/api";

async function req(path, opts = {}) {
  const r = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export const api = {
  health: () => req("/健康"),
  overview: (id = 1) => req("/总览?端ID=" + id),
  devices: () => req("/端签页"),
  sessions: (id) => req(id == null ? "/会话簿" : "/会话簿?端ID=" + id),
  openSession: (body) => req("/会话簿/开", { method: "POST", body: JSON.stringify(body) }),
  wills: (id) => req(id == null ? "/遗言格" : "/遗言格?端ID=" + id),
  attach: (body) => req("/附着条", { method: "POST", body: JSON.stringify(body) }),
  offline: (body) => req("/离线槌", { method: "POST", body: JSON.stringify(body) }),
  deliveries: (id) => req(id == null ? "/投递廊" : "/投递廊?端ID=" + id),
  deliveryEligibility: (id) => req("/投递廊/资格?投递ID=" + id),
  flush: (body) => req("/投递廊/冲", { method: "POST", body: JSON.stringify(body) }),
  voidD: (body) => req("/投递廊/废", { method: "POST", body: JSON.stringify(body) }),
  receipts: (id) => req(id == null ? "/收条栏" : "/收条栏?端ID=" + id),
  reconnect: (body) => req("/重连口", { method: "POST", body: JSON.stringify(body) }),
  policy: (id = 1) => req("/规钉页?端ID=" + id),
  setPolicy: (body) => req("/规钉页", { method: "POST", body: JSON.stringify(body) }),
  half: (id) => req(id == null ? "/半投途" : "/半投途?端ID=" + id),
  halfStart: (body) => req("/半投途/起", { method: "POST", body: JSON.stringify(body) }),
  halfFinish: (body) => req("/半投途/收", { method: "POST", body: JSON.stringify(body) }),
  events: (id) => req(id == null ? "/事件读" : "/事件读?端ID=" + id),
  verify: (id = 1) => req("/互证屏?端ID=" + id),
  setVerify: (body) => req("/互证屏", { method: "POST", body: JSON.stringify(body) }),
};
