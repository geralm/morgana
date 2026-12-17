import { createContext, useContext } from "react";
import { ApiClient } from "../api/ApiClient";
import { AuthApi } from "../api/AuthApi";
import { EventStream } from "../api/EventStream";
import { MessagesApi } from "../api/MessagesApi";
import { ReviewApi } from "../api/ReviewApi";
import { SettingsApi } from "../api/SettingsApi";
import { CatalogApi } from "../api/CatalogApi";
import { SetupApi } from "../api/SetupApi";
import { UnprocessedApi } from "../api/UnprocessedApi";
import { PlansApi } from "../api/PlansApi";
import { MovementsApi } from "../api/MovementsApi";
import { AccountsApi } from "../api/AccountsApi";
import { HistoryApi } from "../api/HistoryApi";
import { AnalysisApi } from "../api/AnalysisApi";
import { FeedbackApi } from "../api/FeedbackApi";

/** The API clients and the event stream, built once for the whole app. */
export class AppServices {
  readonly client = new ApiClient();
  readonly setup = new SetupApi(this.client);
  readonly auth = new AuthApi(this.client);
  readonly settings = new SettingsApi(this.client);
  readonly catalog = new CatalogApi(this.client);
  readonly messages = new MessagesApi(this.client);
  readonly review = new ReviewApi(this.client);
  readonly unprocessed = new UnprocessedApi(this.client);
  readonly plans = new PlansApi(this.client);
  readonly movements = new MovementsApi(this.client);
  readonly accounts = new AccountsApi(this.client);
  readonly history = new HistoryApi(this.client);
  readonly analysis = new AnalysisApi(this.client);
  readonly feedback = new FeedbackApi(this.client);
  readonly events = new EventStream();
}

export const AppServicesContext = createContext<AppServices | null>(null);

export function useServices(): AppServices {
  const services = useContext(AppServicesContext);
  if (services === null) {
    throw new Error("AppServicesContext is missing");
  }
  return services;
}
