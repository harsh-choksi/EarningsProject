# Event-Based Earnings Prediction Pipeline

Can public earnings data help predict the direction of a stock’s immediate price reaction? Our team tested that question with a reproducible pipeline and a time-based split.

## My contribution

I wrote Python scripts using yfinance to retrieve daily stock prices and earnings dates. I built event windows spanning three trading days before and after each announcement, helped define the prediction target and checked repeated runs for consistency.

The database schema, feature engineering and model evaluation were team contributions. The results below describe the team project.

## Results and limits

Logistic regression improved slightly on the majority-class baseline. The other models performed similarly or slightly worse. The results suggest limited predictive signal from public earnings information alone.

## Team workflow

1. **Collect market and earnings data.** Retrieve daily open, high, low, close and volume data along with actual and estimated earnings per share and earnings surprises.
2. **Align events.** Store both datasets in SQLite and construct a window from three trading days before each announcement to three trading days after it.
3. **Build features.** Use momentum, volatility, volume patterns, technical indicators and earnings history.
4. **Evaluate classifiers.** Split observations by time to reduce look-ahead bias and compare predictions against the majority-class baseline.
