import { EmptyState } from '../../components/EmptyState';
import { QuietMark } from '../../components/QuietMark';

export function OutputsEmpty({ copy }) {
  return <EmptyState mark={copy.mark ? <QuietMark kind={copy.mark} /> : null} title={copy.title} detail={copy.detail} />;
}
