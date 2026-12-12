import { MARK_SIZES } from '../../../common/agentMarks.mjs';
import { quietMark } from '../../../common/quietMarks.mjs';
import { Fold } from './Fold';

export function QuietMark({ kind, owner = null }) {
  const { shape, color, state } = quietMark(kind, owner);
  return <Fold shape={shape} color={color} state={state} size={MARK_SIZES.hero} />;
}
