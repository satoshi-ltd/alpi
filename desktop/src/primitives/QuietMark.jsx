import { MARK_SIZES } from "../../../common/agentMarks.mjs";
import { quietMark } from "../../../common/quietMarks.mjs";
import Fold from "./Fold.jsx";

export default function QuietMark({ kind, owner = null }) {
  const { shape, color, state } = quietMark(kind, owner);
  return <Fold shape={shape} color={color} state={state} size={MARK_SIZES.hero} />;
}
