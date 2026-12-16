import { createApp } from 'vue';
import App from './App.jsx';
import { startTranslations } from './i18n';
import './style.css';

createApp(App).mount('#root');
startTranslations();
