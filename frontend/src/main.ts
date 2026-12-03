import { registerLocaleData } from '@angular/common';
import localeFr from '@angular/common/locales/fr';
import { bootstrapApplication } from '@angular/platform-browser';
import { AppComponent } from './app/app.component';
import { appConfig } from './app/app.config';

// Les pipes date, number et percent affichent « 12,5 » et « 24/02/2016 » grâce à la locale française.
registerLocaleData(localeFr);

bootstrapApplication(AppComponent, appConfig).catch((err) => console.error(err));
