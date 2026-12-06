import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

const DEPTHS = [
  {
    value: "全拒冲",
    title: "冻结全拒冲",
    desc: "冻结窗开启后，该端投递廊里的冲投一律裁决失败——冻结开启前就已待投的 d-frz-pend 也不得冲成功、不得新增收条；事件读记为「冻结拦截」。",
  },
  {
    value: "待投可冲",
    title: "待投可冲",
    desc: "冻结开启前已在廊的待投（如 d-frz-pend、frz-pend-pack2）仍可冲成并落收条；冻结期内新入廊的异常（如另开会话 sess-frz-new 打出的新异常）一律拦截、不落收条。",
  },
];

export default function Policy() {
  const [devices, setDevices] = useState([]);
  const [did, setDid] = useState(1);
  const [pol, setPol] = useState(null);

  // 全局规钉卡草稿
  const [ttl, setTtl] = useState(300);
  const [auto, setAuto] = useState("是");
  const [voidR, setVoidR] = useState("否");
  // 冻结窗卡草稿（只代表本页未保存的选择）
  const [freezeDraft, setFreezeDraft] = useState("否");
  // 深度档卡草稿
  const [depthDraft, setDepthDraft] = useState("全拒冲");

  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState("");

  const load = async (id) => {
    const [devs, p] = await Promise.all([api.devices(), api.policy(id)]);
    setDevices(devs.列表 || []);
    setPol(p);
    setTtl(p.ttl_sec);
    setAuto(p.auto_fire);
    setVoidR(p.void_on_reconnect);
    setFreezeDraft(p.freeze ?? "否");
    setDepthDraft(p.freeze_depth || "全拒冲");
  };

  useEffect(() => {
    load(1).catch((e) => setMsg("加载规钉失败：" + e.message));
  }, []);

  const switchDevice = async (id) => {
    setDid(id);
    setMsg("");
    try {
      await load(id);
    } catch (e) {
      setMsg("切换端失败：" + e.message);
    }
  };

  const freezeDirty = pol != null && freezeDraft !== (pol.freeze ?? "否");
  const depthDirty = pol != null && depthDraft !== (pol.freeze_depth || "全拒冲");
  const globalDirty =
    pol != null &&
    (ttl !== pol.ttl_sec || auto !== pol.auto_fire || voidR !== pol.void_on_reconnect);

  const runSave = async (key, body, okText) => {
    setBusy(key);
    setMsg("");
    try {
      const r = await api.setPolicy(body);
      setMsg(formatResult(r) || okText);
      await load(did);
    } catch (e) {
      setMsg("保存失败：" + e.message);
    } finally {
      setBusy("");
    }
  };

  return (
    <div>
      <h1>规钉页</h1>
      <p className="lead">
        规钉按端而立：TTL、异常自动投递、重连作废是全局口径；<b>冻结开闭</b>与<b>冻结冲投深度档</b>是两张独立卡片、各自保存——
        开冻结不会重置深度，换深度也不会动冻结开闭。未点保存的改动只留在本页，退出即退回服务器当前档，冲投资格随之不变。
      </p>

      <div className="row">
        <label>
          规钉所管端（冻结/深度按端生效）
          <select value={did} onChange={(e) => switchDevice(+e.target.value)}>
            {devices.map((d) => (
              <option key={d.id} value={d.id}>
                {d.id} · {d.name}（{d.site}）
              </option>
            ))}
          </select>
        </label>
        <button className="secondary" onClick={() => load(did)}>刷新旁读</button>
      </div>

      {pol && (
        <div className="kpi">
          <div className="cell">
            <div className="n" style={{ fontSize: 20 }}>{pol.端名 || `端${pol.端ID}`}</div>
            <div className="l">当前规钉端（ID {pol.端ID}）</div>
          </div>
          <div className={"cell cell-key " + (pol.freeze === "是" ? "is-frozen" : "")} id="cell-freeze">
            <div className="n" id="read-freeze">{pol.freeze}</div>
            <div className="l">① 冻结开闭（旁读格）</div>
          </div>
          <div className="cell cell-key" id="cell-depth">
            <div className="n" id="read-depth" style={{ fontSize: 20 }}>{pol.freeze_depth}</div>
            <div className="l">② 冻结冲投深度档（旁读格）</div>
          </div>
          <div className="cell">
            <div className="n">{pol.freeze_epoch ?? 0}</div>
            <div className="l">当前冻结轮次（每开一轮 +1）</div>
          </div>
          <div className="cell"><div className="n">{pol.ttl_sec}</div><div className="l">TTL秒</div></div>
          <div className="cell"><div className="n" style={{ fontSize: 20 }}>{pol.auto_fire}</div><div className="l">异常自动投递</div></div>
          <div className="cell"><div className="n" style={{ fontSize: 20 }}>{pol.void_on_reconnect}</div><div className="l">重连作废</div></div>
        </div>
      )}

      <div className="cards">
        <div className="panel card">
          <h2 className="card-title">全局规钉</h2>
          <p className="card-note">遗嘱 TTL、异常断开是否自动入廊投递、重连是否作废。对所有端生效。</p>
          <div className="row">
            <label>TTL秒<input type="number" value={ttl} onChange={(e) => setTtl(+e.target.value || 0)} /></label>
            <label>自动投递
              <select value={auto} onChange={(e) => setAuto(e.target.value)}>
                <option value="是">是</option><option value="否">否</option>
              </select>
            </label>
            <label>重连作废
              <select value={voidR} onChange={(e) => setVoidR(e.target.value)}>
                <option value="否">否</option><option value="是">是</option>
              </select>
            </label>
            <button onClick={() => runSave("global", { 端ID: did, TTL秒: ttl, 自动投递: auto, 重连作废: voidR })} disabled={busy === "global"}>
              {busy === "global" ? "保存中…" : "保存全局规钉"}
            </button>
          </div>
          {globalDirty && <div className="dirty">有未保存改动：仅存在于本页草稿，退出不生效。</div>}
        </div>

        <div className="panel card card-freeze">
          <h2 className="card-title">冻结窗 · 开闭</h2>
          <p className="card-note">
            冻结开闭本身没有深度口径，它只是该端冻结窗的开/关。开窗后冲投如何裁决，由右侧「深度档」决定；
            乙端（边端乙）保持关闭时，其对照袋 unfrz-eth 不受甲端冻结影响。
          </p>
          <div className="row">
            <label>冻结窗
              <select value={freezeDraft} onChange={(e) => setFreezeDraft(e.target.value)}>
                <option value="否">否（关窗）</option>
                <option value="是">是（开窗）</option>
              </select>
            </label>
            <button onClick={() => runSave("freeze", { 端ID: did, 冻结: freezeDraft })} disabled={busy === "freeze"}>
              {busy === "freeze" ? "保存中…" : "保存冻结开闭"}
            </button>
            <button className="secondary" onClick={() => { setFreezeDraft(pol?.freeze ?? "否"); setMsg("已撤销本卡未保存选择"); }}>撤销草稿</button>
          </div>
          {freezeDirty
            ? <div className="dirty">冻结选择未保存：服务器仍是「{pol?.freeze}」，此刻冲投资格按服务器当前开闭与深度裁决。</div>
            : <div className="saved-hint">已与服务器一致：冻结 {pol?.freeze}（轮次 {pol?.freeze_epoch ?? 0}）。</div>}
        </div>

        <div className="panel card card-depth">
          <h2 className="card-title">冻结冲投 · 深度档</h2>
          <p className="card-note">深度口径只作用于冻结窗开启后的冲投裁决；换面后同构再冻再冲，已待投袋的成败必须反过来。</p>
          <div className="depth-opts">
            {DEPTHS.map((d) => (
              <label key={d.value} className={"depth-opt" + (depthDraft === d.value ? " picked" : "")}>
                <input
                  type="radio"
                  name="freeze-depth"
                  value={d.value}
                  checked={depthDraft === d.value}
                  onChange={() => setDepthDraft(d.value)}
                />
                <span className="depth-body">
                  <span className="depth-title">{d.title}<code>{d.value}</code></span>
                  <span className="depth-desc">{d.desc}</span>
                </span>
              </label>
            ))}
          </div>
          <div className="row" style={{ marginTop: 12 }}>
            <button onClick={() => runSave("depth", { 端ID: did, 冻结深度: depthDraft })} disabled={busy === "depth"}>
              {busy === "depth" ? "保存中…" : "保存深度档"}
            </button>
            <button className="secondary" onClick={() => { setDepthDraft(pol?.freeze_depth || "全拒冲"); setMsg("已撤销深度草稿"); }}>撤销草稿</button>
          </div>
          {depthDirty
            ? <div className="dirty">深度档未保存：服务器仍是「{pol?.freeze_depth}」；未保存就退出，深度与冲投资格退回上一已存档。</div>
            : <div className="saved-hint">已与服务器一致：深度档「{pol?.freeze_depth}」。</div>}
        </div>
      </div>

      {msg && <div className="msg" id="policy-msg">{msg}</div>}
    </div>
  );
}
