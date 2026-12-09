"""Recompute metrics and diagnostics from the submitted event table."""
import argparse
from pathlib import Path
import pandas as pd
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, roc_auc_score
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from run import MARKET, evaluate

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=Path('data'))
    parser.add_argument('--output', type=Path, default=Path('results'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    e = pd.read_csv(args.data / 'events.csv', parse_dates=['session'])
    a = pd.read_csv(args.data / 'event_audit.csv')
    assert not e.duplicated(['ticker', 'session']).any()
    assert len(e) == a.status.eq('included').sum()
    assert e.outperformed.eq(e.excess_return.gt(0)).all()
    matched = e.dropna(subset=['eps_surprise'])
    metrics = pd.DataFrame(evaluate(e, 'all_eligible_events', False)
                           + evaluate(matched, 'matched_eps_events', True)
                           + evaluate(e[e.ticker != 'TSLA'], 'without_TSLA', False))
    train = e[e.session < '2024-01-01']
    test = e[e.session >= '2024-01-01'].copy()
    diagnostics = []
    for name, weighting in [('market_only', None), ('class_weighted', 'balanced')]:
        model = make_pipeline(StandardScaler(), LogisticRegression(class_weight=weighting))
        model.fit(train[MARKET], train.outperformed)
        test[f'{name}_prediction'] = model.predict(test[MARKET])
        test[f'{name}_probability'] = model.predict_proba(test[MARKET])[:, 1]
        if weighting is not None:
            alternative = pd.DataFrame([{
                'cohort': 'all_eligible_events', 'model': name, 'train_n': len(train),
                'holdout_n': len(test), 'holdout_positives': int(test.outperformed.sum()),
                'balanced_accuracy': balanced_accuracy_score(test.outperformed, test[f'{name}_prediction']),
                'roc_auc': roc_auc_score(test.outperformed, test[f'{name}_probability']),
            }])
            metrics = pd.concat([metrics, alternative], ignore_index=True)
        for timing, rows in [('all', test), *test.groupby('timing')]:
            tn, fp, fn, tp = confusion_matrix(
                rows.outperformed, rows[f'{name}_prediction'], labels=[0, 1]
            ).ravel()
            auc = roc_auc_score(rows.outperformed, rows[f'{name}_probability'])
            diagnostics.append(dict(model=name, timing=timing, n=len(rows),
                                    tn=tn, fp=fp, fn=fn, tp=tp, auc=auc))
    metrics.to_csv(args.output / 'metrics.csv', index=False)
    test.to_csv(args.output / 'holdout_predictions.csv', index=False)
    pd.DataFrame(diagnostics).to_csv(args.output / 'diagnostics.csv', index=False)
    print(metrics.to_string(index=False))
    print(pd.DataFrame(diagnostics).to_string(index=False))

if __name__ == '__main__':
    main()
