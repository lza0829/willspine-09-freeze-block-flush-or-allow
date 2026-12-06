/** 把接口对象收成可读中文行，不往页面甩原始 JSON。 */
export function formatResult(data) {
  if (data == null) return "";
  if (typeof data !== "object") return String(data);
  if (Array.isArray(data)) {
    if (!data.length) return "无";
    return data.map((x, i) => `${i + 1}. ${formatResult(x)}`).join("\n");
  }

  const lines = [];
  const skip = new Set();

  if (data.结果 != null) lines.push(`结果：${data.结果}`);
  if (data.说明 != null) lines.push(`说明：${data.说明}`);
  if (data.原因 != null) lines.push(`原因：${data.原因}`);

  if (data.旧会话 != null) lines.push(`旧会话：${data.旧会话}`);
  if (data.新会话 && typeof data.新会话 === "object") {
    const s = data.新会话;
    lines.push(
      `新会话：${s.id} · ${s.client_id || "-"} · ${s.state || "-"}` +
        (s.attached_will_id ? ` · 遗言${s.attached_will_id}` : " · 未挂遗言")
    );
    skip.add("新会话");
  }
  if (data.规钉作废 != null) lines.push(`规钉作废：${data.规钉作废}`);
  if (Array.isArray(data.待投处置)) {
    if (!data.待投处置.length) lines.push("待投处置：无");
    else {
      lines.push("待投处置：");
      data.待投处置.forEach((a) => {
        lines.push(`  投递${a.投递ID} → ${a.动作}`);
      });
    }
    skip.add("待投处置");
  }

  if (data.会话 && typeof data.会话 === "object") {
    const s = data.会话;
    lines.push(`会话：${s.id} · ${s.state} · 客户端 ${s.client_id}`);
    skip.add("会话");
  }
  if (data.投递 && typeof data.投递 === "object") {
    const d = data.投递;
    lines.push(`投递：${d.id} · ${d.state} · ${d.topic || ""}`);
    skip.add("投递");
  }
  if (data.收条 && typeof data.收条 === "object") {
    const r = data.收条;
    lines.push(`收条：${r.id} · ${r.code} · ${r.detail || ""}`);
    skip.add("收条");
  }

  if (data.id != null && data.client_id != null) {
    lines.push(`会话 ${data.id} · ${data.client_id} · ${data.state}`);
  } else if (data.id != null && data.topic != null && data.payload != null) {
    lines.push(`遗言 ${data.id} · ${data.topic} · ${data.state}`);
  } else if (data.id != null && data.target != null) {
    lines.push(`半投 ${data.id} · ${data.target} · ${data.state}`);
  } else if (data.id != null && data.projection != null) {
    lines.push(`投影 ${data.id} · ${data.kind} · ${data.projection}`);
  } else if (data["裁决"] != null && data["投递ID"] != null) {
    // 「说明」已在函数开头按通用字段输出，这里不再重复。
    lines.push(`投递 ${data["投递ID"]} · 状态 ${data["当前状态"] || "-"}`);
    lines.push(`冻结开闭：${data["冻结"]}　深度档：${data["深度档"]}　轮次 ${data["冻结轮次"]}/${data["出生轮次"]}`);
    lines.push(`入廊阶段：${data["入廊阶段"]}`);
    lines.push(`冲投资格：${data["可冲"] ? "可冲" : "不可冲"}（${data["裁决"]}）`);
    return lines.join("\n");
  } else if (data.id != null && data.ttl_sec != null) {
    lines.push(
      `规钉已存 · TTL ${data.ttl_sec}秒 · 自动投递 ${data.auto_fire} · 重连作废 ${data.void_on_reconnect}`
    );
    if (data.freeze_depth != null) {
      lines.push(
        `端${data.端ID || 1}${data.端名 ? "·" + data.端名 : ""}：冻结开闭 ${data.freeze} · 冻结冲投深度 ${data.freeze_depth} · 冻结轮次 ${data.freeze_epoch ?? 0}`
      );
    } else {
      lines.push(`冻结 ${data.freeze}`);
    }
  }

  if (!lines.length) {
    for (const [k, v] of Object.entries(data)) {
      if (skip.has(k) || v == null || typeof v === "object") continue;
      lines.push(`${k}：${v}`);
    }
  }
  return lines.join("\n") || "完成";
}
