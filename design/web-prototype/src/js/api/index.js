window.SL = window.SL || {};

SL.api = !SL.config.apiBase ? SL.apiMock() : SL.config.apiStyle === "spec" ? SL.apiHttp(SL.config.apiBase) : SL.apiFlask(SL.config.apiBase);
