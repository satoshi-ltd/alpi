import { modelFacts } from "../../../common/modelFacts.mjs";
import { HeaderDetail } from "../primitives/ChatHeader.jsx";
import styles from "./ModelCard.module.css";

export default function ModelCard({ model, provider }) {
  const rows = modelFacts(model.id, provider, model.label);
  return (
    <div className={`anim-menu ${styles.card}`} style={{ "--menu-dy": "4px", transformOrigin: "right center" }} data-model-card={model.id}>
      {rows.map((r) => (
        <HeaderDetail key={r.key} label={r.label} dense>
          <span className={r.mono ? `mono ${styles.value}` : styles.value} data-fact={r.key}>{r.value}</span>
        </HeaderDetail>
      ))}
    </div>
  );
}
