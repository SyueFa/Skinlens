window.SL = window.SL || {};

SL.api = SL.config.apiBase ? SL.apiHttp(SL.config.apiBase) : SL.apiMock();
