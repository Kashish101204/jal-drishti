"""The LSTM forecaster (F14, blueprint §7.4), in PyTorch (CPU; decisions.md D-113).

§7.4: "1 to 2 LSTM layers with 32 to 64 units, dropout 0.2, dense output; Adam optimiser, early
stopping". The network reads 48 steps (value + hour-of-day sin/cos, all scaled) and outputs the
next 36 steps (6 hours) at once.
"""

from __future__ import annotations

import copy

import numpy as np
import torch
from torch import nn

from backend.ml.forecast.settings import LstmSettings


class LSTMForecaster(nn.Module):
    def __init__(self, n_features: int, units: int, layers: int, dropout: float, output_steps: int):
        super().__init__()
        # Between two LSTM layers PyTorch applies the dropout itself; after the last layer, here.
        self.lstm = nn.LSTM(
            n_features,
            units,
            num_layers=layers,
            batch_first=True,
            dropout=dropout if layers > 1 else 0.0,
        )
        self.dropout = nn.Dropout(dropout)
        self.dense = nn.Linear(units, output_steps)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.lstm(x)  # (batch, steps, units)
        return self.dense(self.dropout(out[:, -1, :]))  # the last step's state -> all outputs


def predict(model: LSTMForecaster, X: np.ndarray) -> np.ndarray:
    model.eval()
    with torch.no_grad():
        return model(torch.as_tensor(X, dtype=torch.float32)).numpy().astype(float)


def train_lstm(
    X_train: np.ndarray,
    Y_train: np.ndarray,
    X_val: np.ndarray,
    Y_val: np.ndarray,
    s: LstmSettings,
    *,
    output_steps: int,
) -> tuple[LSTMForecaster, dict[str, list[float]]]:
    """Adam on mean squared error; stops when the validation loss has not improved for
    `patience` epochs and keeps the best weights. Seeded, so a rerun gives the same model.

    The training windows are visited in a shuffled order each epoch (usual for gradient descent);
    the split itself is chronological, so the model never sees validation or test data."""
    torch.manual_seed(s.seed)
    rng = np.random.default_rng(s.seed)
    model = LSTMForecaster(X_train.shape[2], s.units, s.layers, s.dropout, output_steps)
    optimiser = torch.optim.Adam(model.parameters(), lr=s.learning_rate)
    loss_fn = nn.MSELoss()
    xt, yt = torch.as_tensor(X_train, dtype=torch.float32), torch.as_tensor(
        Y_train, dtype=torch.float32
    )
    xv, yv = torch.as_tensor(X_val, dtype=torch.float32), torch.as_tensor(
        Y_val, dtype=torch.float32
    )
    history: dict[str, list[float]] = {"train_loss": [], "validation_loss": []}
    best, best_state, waited = float("inf"), copy.deepcopy(model.state_dict()), 0
    for _epoch in range(s.max_epochs):
        model.train()
        order = rng.permutation(len(xt))
        total = 0.0
        for i in range(0, len(order), s.batch_size):
            batch = torch.as_tensor(order[i : i + s.batch_size])
            optimiser.zero_grad()
            loss = loss_fn(model(xt[batch]), yt[batch])
            loss.backward()
            optimiser.step()
            total += loss.item() * len(batch)
        model.eval()
        with torch.no_grad():
            val_loss = float(loss_fn(model(xv), yv))
        history["train_loss"].append(total / len(xt))
        history["validation_loss"].append(val_loss)
        if val_loss < best:
            best, best_state, waited = val_loss, copy.deepcopy(model.state_dict()), 0
        else:
            waited += 1
            if waited >= s.patience:
                break
    model.load_state_dict(best_state)
    model.eval()
    return model, history
