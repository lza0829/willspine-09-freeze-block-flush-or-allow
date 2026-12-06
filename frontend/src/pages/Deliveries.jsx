import React, { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

const STATE_FILTERS = ["全部", "待投", "半投", "已投", "作废"];

export default function Deliveries() {
  const [did, setDid] = useState(1);
  const [list, setList] = useState([]);
  const [tid, setTid] = useState(1);
  const [filter, setFilter] = useState("全部");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState("");

  const load = async () => setList((await api.deliveries(did)).列表 || []);
  useEffect(() => { load().catch(console.error); }, [did]);

  const shown = useMemo(
    () => (filter === "全部" ? list : list.filter((d) => d.state === filter)),
    [list, filter]
  );
  const pendingCount = list.filter((d) => d.state === "待投").length;

  const flush = async () => {
    setBusy("flush");
    try {
      setMsg(formatResult(await api.flush({ 投递ID: tid })));
      await load();
    } catch (e) {
      setMsg("冲投失败：" + e.message);
    } finally {
      setBusy("");
    }
  };
  const eligibility = async () => {
    setBusy("elig");
    try {
      setMsg(formatResult(await api.deliveryEligibility(tid)));
    } catch (e) {
      setMsg("资格旁读失败：" + e.message);
    } finally {
      setBusy("");
    }
  };
  const voidD = async () => {
    setBusy("void");
    try {
      setMsg(formatResult(await api.voidD({ 投递ID: tid, 原因: "人工作废" })));
      await load();
    } catch (e) {
      setMsg("作废失败：" + e.message);
    } finally {
      setBusy("");
    }
  };

  const phaseClass = (p) =>
    p === "冻期新异" ? "tag tag-new" : p === "冻前待投" ? "tag tag-old" : "tag tag-normal";

  return (
    <div>
      <h1>投递廊</h1>
      <p className="lead">
        异常断开触发的遗言投递队列。冲投受规钉冻结窗与深度档裁决：冻结拦截只留事件、不落收条，投递仍保持待投可见。
        当前端 {did} 廊内待投 {pendingCount} 条。
      </p>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <label>投递ID<input type="number" value={tid} onChange={(e) => setTid(+e.target.value || 1)} /></label>
        <label>状态筛选
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            {STATE_FILTERS.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <button onClick={flush} disabled={busy === "flush"}>{busy === "flush" ? "冲投中…" : "冲投"}</button>
        <button className="secondary" onClick={eligibility} disabled={busy === "elig"}>资格旁读</button>
        <button className="secondary" onClick={voidD} disabled={busy === "void"}>作废</button>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>遗言</th><th>会话</th><th>主题/单号</th><th>状态</th><th>入廊阶段</th><th>原因</th><th>时间</th></tr></thead>
          <tbody>
            {shown.map((d) => (
              <tr key={d.id} className={d.state === "待投" && d.冻结阶段 === "冻期新异" ? "row-frozen-new" : ""}>
                <td>{d.id}</td><td>{d.will_id}</td><td>{d.session_id}</td>
                <td className="topic-cell">{d.topic}</td>
                <td><span className={"state state-" + d.state}>{d.state}</span></td>
                <td>{d.冻结阶段 ? <span className={phaseClass(d.冻结阶段)}>{d.冻结阶段}</span> : "-"}</td>
                <td>{d.reason}</td><td>{d.at}</td>
              </tr>
            ))}
            {!shown.length && <tr><td colSpan={8} className="empty">该筛选下没有投递</td></tr>}
          </tbody>
        </table>
      </div>
      {msg && <div className="msg" id="delivery-msg">{msg}</div>}
    </div>
  );
}
