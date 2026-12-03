import { registerLocaleData } from '@angular/common';
import localeFr from '@angular/common/locales/fr';
import { LOCALE_ID } from '@angular/core';
import { TestBed } from '@angular/core/testing';

// Même locale que l'application (main.ts) : « 0,81 » et non « 0.81 », dates en jj/MM/aaaa.
registerLocaleData(localeFr);
beforeEach(() => TestBed.configureTestingModule({ providers: [{ provide: LOCALE_ID, useValue: 'fr-FR' }] }));

// jsdom ne sait pas dessiner : getContext() du <canvas> renvoie null. Les composants graphiques le gèrent (ils n'affichent
// rien), et on évite ainsi les messages « Not implemented » dans la sortie des tests.
HTMLCanvasElement.prototype.getContext = (() => null) as typeof HTMLCanvasElement.prototype.getContext;
